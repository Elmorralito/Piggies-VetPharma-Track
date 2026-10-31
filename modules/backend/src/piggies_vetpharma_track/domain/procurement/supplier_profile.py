"""Optional supplier identification number and contact channels."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import urlsplit

from piggies_vetpharma_track.domain.procurement.errors import InvalidSupplierContactError

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCHEME = re.compile(r"^(https?)://(.*)$", re.IGNORECASE)
_MAX_CONTACTS = 20


@dataclass(frozen=True, slots=True)
class SupplierContactDraft:
    """One supplier contact before it is stored."""

    name: str | None
    phone: str | None
    email: str | None
    webpage: str | None
    is_primary: bool = False


def prepare_industry(value: str | None) -> str | None:
    """Blank industries are stored as absent."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > 128 or any(char in text for char in "\n\r\t"):
        raise InvalidSupplierContactError(
            "Industry must be a single line of at most 128 characters",
        )
    return text


def distinct_industries(values: Sequence[str | None]) -> tuple[str, ...]:
    """One suggestion per industry, ignoring letter case, in alphabetical order."""
    ranked = [text.strip() for text in values if text and text.strip()]
    ranked.sort(key=lambda item: (item.casefold(), item))
    seen: set[str] = set()
    unique: list[str] = []
    for text in ranked:
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        unique.append(text)
    return tuple(unique)


def prepare_identification_number(value: str | None) -> str | None:
    """Blank identification numbers are stored as absent."""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > 64 or any(char in text for char in "\n\r\t"):
        raise InvalidSupplierContactError(
            "Identification number must be a single line of at most 64 characters",
        )
    return text


def prepare_supplier_contacts(
    contacts: Sequence[SupplierContactDraft],
) -> tuple[SupplierContactDraft, ...]:
    """Drop empty contacts, normalize channels, and keep a single main contact."""
    if len(contacts) > _MAX_CONTACTS:
        raise InvalidSupplierContactError("A supplier can have at most 20 contacts")
    kept: list[SupplierContactDraft] = []
    for index, contact in enumerate(contacts):
        prepared = _prepare_one(index, contact)
        if prepared is not None:
            kept.append(prepared)
    if not kept:
        return ()
    primary = [index for index, contact in enumerate(kept) if contact.is_primary]
    if len(primary) > 1:
        raise InvalidSupplierContactError("Only one contact can be the main contact")
    if not primary:
        kept[0] = replace(kept[0], is_primary=True)
    return tuple(kept)


def _blank(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def _prepare_one(index: int, contact: SupplierContactDraft) -> SupplierContactDraft | None:
    name = _blank(contact.name)
    phone = _blank(contact.phone)
    email = _blank(contact.email)
    webpage = _blank(contact.webpage)
    if name is None and phone is None and email is None and webpage is None:
        return None
    details: dict[str, Any] = {"index": index}
    if name is not None and len(name) > 255:
        raise InvalidSupplierContactError("Contact name is too long", details=details)
    if phone is not None and len(phone) > 64:
        raise InvalidSupplierContactError("Contact phone is too long", details=details)
    if email is not None and (len(email) > 255 or _EMAIL.fullmatch(email) is None):
        raise InvalidSupplierContactError("Contact email is not valid", details=details)
    if webpage is not None:
        webpage = _normalize_webpage(webpage, details)
    return SupplierContactDraft(
        name=name,
        phone=phone,
        email=email,
        webpage=webpage,
        is_primary=contact.is_primary,
    )


def _normalize_webpage(value: str, details: dict[str, Any]) -> str:
    match = _SCHEME.match(value)
    text = f"{match.group(1).lower()}://{match.group(2)}" if match else f"https://{value}"
    if len(text) > 512 or any(char.isspace() for char in value):
        raise InvalidSupplierContactError("Contact webpage is not a valid address", details=details)
    parsed = urlsplit(text)
    host = parsed.hostname or ""
    if parsed.scheme not in {"http", "https"} or not host or ("." not in host and host != "localhost"):
        raise InvalidSupplierContactError("Contact webpage is not a valid address", details=details)
    return text
