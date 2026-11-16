"""S3-backed ``DocumentStore`` for receipt PDFs (metadata stays in Postgres).

Puts/gets object bytes under the server-generated ``storage_key``. Postgres
keeps only metadata (+ optional legacy ``content`` during migration). SSE-S3
is configured on the bucket; optional gzip is off by default because PDFs are
already compressed.
"""

from __future__ import annotations

import gzip
import hashlib
import logging
from typing import Any, Protocol
from uuid import UUID, uuid4

from botocore.exceptions import ClientError  # type: ignore[import-untyped]
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.orm import Session, undefer

from piggies_vetpharma_track.application.ports.receipt_intelligence import (
    DocumentMetadata,
    StoredDocument,
)
from piggies_vetpharma_track.domain.receipt_intelligence.errors import (
    DuplicateReceiptDocumentError,
    ReceiptImportNotFoundError,
)
from piggies_vetpharma_track.infrastructure.persistence.models.receipt_intelligence import (
    ReceiptDocumentBundle,
)
from piggies_vetpharma_track.infrastructure.persistence.repositories.receipt_import import (
    _duplicate_details,
    _stored,
)

logger = logging.getLogger(__name__)

_META_SHA256 = "sha256"
_META_COMPRESSED = "piggies-compressed"
_COMPRESS_GZIP = "gzip"
_SESSION_ROLLBACK_KEYS = "_piggies_s3_rollback_keys"
_SESSION_BLOBS = "_piggies_s3_blobs"
_SESSION_HOOKS = "_piggies_s3_hooks"


class ObjectBlobStore(Protocol):
    """Byte put/get/delete behind a server-generated object key."""

    def put(self, *, key: str, body: bytes, content_type: str, sha256: str) -> None:
        """Store ``body`` at ``key`` (overwrite is allowed for idempotent migrate)."""

    def get(self, *, key: str) -> bytes:
        """Return original PDF bytes for ``key``."""

    def delete(self, *, key: str) -> None:
        """Best-effort delete; missing keys are ignored."""


class S3ObjectBlobStore:
    """boto3 S3 (or S3-compatible) blob adapter."""

    def __init__(
        self,
        *,
        bucket: str,
        client: Any,
        compress: bool = False,
    ) -> None:
        self._bucket = bucket
        self._client = client
        self._compress = compress

    def put(self, *, key: str, body: bytes, content_type: str, sha256: str) -> None:
        payload = body
        extra: dict[str, str] = {
            _META_SHA256: sha256,
            _META_COMPRESSED: _COMPRESS_GZIP if self._compress else "none",
        }
        put_kwargs: dict[str, object] = {
            "Bucket": self._bucket,
            "Key": key,
            "Body": payload if not self._compress else gzip.compress(payload, compresslevel=6),
            "ContentType": content_type,
            "Metadata": extra,
            "ServerSideEncryption": "AES256",
        }
        if self._compress:
            put_kwargs["ContentEncoding"] = "gzip"
        self._client.put_object(**put_kwargs)

    def get(self, *, key: str) -> bytes:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise ReceiptImportNotFoundError("Receipt document not found") from exc
            raise
        # Decompression follows object metadata, not DOCUMENT_S3_COMPRESS (put-only).
        raw = response["Body"].read()
        encoding = (response.get("ContentEncoding") or "").lower()
        meta = response.get("Metadata") or {}
        if encoding == "gzip" or meta.get(_META_COMPRESSED) == _COMPRESS_GZIP:
            try:
                return gzip.decompress(raw)
            except OSError as exc:
                raise ReceiptImportNotFoundError("Receipt document not found") from exc
        return bytes(raw)

    def delete(self, *, key: str) -> None:
        """Remove the object and all versions/delete markers (versioned buckets)."""
        try:
            to_delete: list[dict[str, str]] = []
            kwargs: dict[str, str] = {"Bucket": self._bucket, "Prefix": key}
            while True:
                response = self._client.list_object_versions(**kwargs)
                for entry in response.get("Versions", []):
                    if entry.get("Key") == key:
                        to_delete.append({"Key": key, "VersionId": entry["VersionId"]})
                for entry in response.get("DeleteMarkers", []):
                    if entry.get("Key") == key:
                        to_delete.append({"Key": key, "VersionId": entry["VersionId"]})
                if not response.get("IsTruncated"):
                    break
                kwargs["KeyMarker"] = response.get("NextKeyMarker", "")
                kwargs["VersionIdMarker"] = response.get("NextVersionIdMarker", "")
            if to_delete:
                # delete_objects caps at 1000; receipt keys are single-object.
                for offset in range(0, len(to_delete), 1000):
                    chunk = to_delete[offset : offset + 1000]
                    self._client.delete_objects(
                        Bucket=self._bucket,
                        Delete={"Objects": chunk, "Quiet": True},
                    )
            else:
                self._client.delete_object(Bucket=self._bucket, Key=key)
        except ClientError:
            logger.warning("s3 delete failed key=%s", key, exc_info=True)


class InMemoryObjectBlobStore:
    """Test double for put/get/delete without AWS."""

    def __init__(self, *, compress: bool = False) -> None:
        self._objects: dict[str, tuple[bytes, str, dict[str, str]]] = {}
        self._compress = compress

    def put(self, *, key: str, body: bytes, content_type: str, sha256: str) -> None:
        payload = gzip.compress(body, compresslevel=6) if self._compress else body
        meta = {
            _META_SHA256: sha256,
            _META_COMPRESSED: _COMPRESS_GZIP if self._compress else "none",
        }
        self._objects[key] = (payload, content_type, meta)

    def get(self, *, key: str) -> bytes:
        try:
            payload, _ctype, meta = self._objects[key]
        except KeyError as exc:
            raise ReceiptImportNotFoundError("Receipt document not found") from exc
        if meta.get(_META_COMPRESSED) == _COMPRESS_GZIP:
            try:
                return gzip.decompress(payload)
            except OSError as exc:
                raise ReceiptImportNotFoundError("Receipt document not found") from exc
        return payload

    def delete(self, *, key: str) -> None:
        self._objects.pop(key, None)


def _ensure_s3_session_hooks(session: Session, blobs: ObjectBlobStore) -> None:
    """On rollback, delete keys put in this transaction; clear the set on commit."""
    session.info[_SESSION_BLOBS] = blobs
    session.info.setdefault(_SESSION_ROLLBACK_KEYS, set())
    if session.info.get(_SESSION_HOOKS):
        return

    def _after_rollback(sess: Session) -> None:
        pending = set(sess.info.get(_SESSION_ROLLBACK_KEYS) or ())
        sess.info[_SESSION_ROLLBACK_KEYS] = set()
        store = sess.info.get(_SESSION_BLOBS)
        if store is None:
            return
        for key in pending:
            store.delete(key=key)

    def _after_commit(sess: Session) -> None:
        sess.info[_SESSION_ROLLBACK_KEYS] = set()

    # MagicMock / non-Session doubles cannot register SQLAlchemy events.
    try:
        event.listen(session, "after_rollback", _after_rollback)
        event.listen(session, "after_commit", _after_commit)
    except AttributeError, TypeError, ValueError, InvalidRequestError:
        return
    session.info[_SESSION_HOOKS] = True


class S3BackedReceiptDocumentStore:
    """``DocumentStore``: Postgres metadata + object-store bytes."""

    def __init__(self, session: Session, blobs: ObjectBlobStore) -> None:
        self._session = session
        self._blobs = blobs

    def put_pdf(self, *, tenant_id: UUID, content: bytes, metadata: DocumentMetadata) -> StoredDocument:
        """Insert metadata and put bytes in object storage. Never writes ``bytea``."""
        existing = self._session.scalar(
            select(ReceiptDocumentBundle.id).where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.sha256 == metadata.sha256,
            )
        )
        if existing is not None:
            raise DuplicateReceiptDocumentError(
                details=_duplicate_details(
                    self._session,
                    tenant_id=tenant_id,
                    bundle_id=existing,
                    sha256=metadata.sha256,
                )
            )
        digest = hashlib.sha256(content).hexdigest()
        if digest != metadata.sha256:
            msg = "PDF sha256 does not match DocumentMetadata.sha256"
            raise ValueError(msg)
        bundle_id = uuid4()
        storage_key = f"ri/{tenant_id}/{bundle_id}"
        self._blobs.put(
            key=storage_key,
            body=content,
            content_type=metadata.mime_type,
            sha256=metadata.sha256,
        )
        _ensure_s3_session_hooks(self._session, self._blobs)
        pending: set[str] = self._session.info[_SESSION_ROLLBACK_KEYS]
        pending.add(storage_key)
        row = ReceiptDocumentBundle(
            tenant_id=tenant_id,
            id=bundle_id,
            storage_key=storage_key,
            sha256=metadata.sha256,
            mime_type=metadata.mime_type,
            byte_size=metadata.byte_size,
            page_count=metadata.page_count,
            original_filename=metadata.original_filename,
            content=None,
            uploaded_by_user_id=metadata.uploaded_by_user_id,
        )
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._blobs.delete(key=storage_key)
            pending.discard(storage_key)
            raise DuplicateReceiptDocumentError(details={"sha256": metadata.sha256}) from exc
        except Exception:
            self._blobs.delete(key=storage_key)
            pending.discard(storage_key)
            raise
        return _stored(row)

    def open(self, *, tenant_id: UUID, storage_key: str) -> bytes:
        """Return PDF bytes. Prefer object store; fall back to legacy ``bytea``."""
        if not storage_key.startswith(f"ri/{tenant_id}/"):
            raise ReceiptImportNotFoundError("Receipt document not found")
        row = self._session.scalar(
            select(ReceiptDocumentBundle)
            .where(
                ReceiptDocumentBundle.tenant_id == tenant_id,
                ReceiptDocumentBundle.storage_key == storage_key,
            )
            .options(undefer(ReceiptDocumentBundle.content))
        )
        if row is None:
            raise ReceiptImportNotFoundError("Receipt document not found")
        if row.content is not None:
            body = bytes(row.content)
            digest = hashlib.sha256(body).hexdigest()
            if digest != row.sha256:
                logger.error(
                    "legacy bytea sha256 mismatch storage_key=%s expected=%s actual=%s",
                    storage_key,
                    row.sha256,
                    digest,
                )
                raise ReceiptImportNotFoundError("Receipt document not found")
            return body
        body = self._blobs.get(key=storage_key)
        digest = hashlib.sha256(body).hexdigest()
        if digest != row.sha256:
            logger.error(
                "object sha256 mismatch storage_key=%s expected=%s actual=%s",
                storage_key,
                row.sha256,
                digest,
            )
            raise ReceiptImportNotFoundError("Receipt document not found")
        return body

    def delete_pdf(self, *, tenant_id: UUID, storage_key: str) -> None:
        """Best-effort object delete after DB purge. Cross-tenant keys are ignored."""
        if not storage_key.startswith(f"ri/{tenant_id}/"):
            return
        self._blobs.delete(key=storage_key)


_s3_client_cache: dict[tuple[str, str, str, str], Any] = {}


def build_s3_client(
    *,
    region: str,
    endpoint_url: str = "",
    access_key_id: str = "",
    secret_access_key: str = "",
) -> Any:
    """Return a process-cached boto3 S3 client. Blank keys use the default credential chain."""
    cache_key = (
        region.strip(),
        endpoint_url.strip(),
        access_key_id.strip(),
        secret_access_key.strip(),
    )
    cached = _s3_client_cache.get(cache_key)
    if cached is not None:
        return cached
    import boto3  # type: ignore[import-untyped]  # local import keeps API light when unused

    kwargs: dict[str, Any] = {"region_name": region}
    if endpoint_url.strip():
        kwargs["endpoint_url"] = endpoint_url.strip()
    if access_key_id.strip() and secret_access_key.strip():
        kwargs["aws_access_key_id"] = access_key_id.strip()
        kwargs["aws_secret_access_key"] = secret_access_key.strip()
    client = boto3.client("s3", **kwargs)
    _s3_client_cache[cache_key] = client
    return client


def clear_s3_client_cache() -> None:
    """Drop cached S3 clients (call after credential rotation / settings reload)."""
    _s3_client_cache.clear()
