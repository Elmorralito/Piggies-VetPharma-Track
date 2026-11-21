"""Normalize and validate reference-product tags."""

from __future__ import annotations

MAX_PRODUCT_TAGS = 20
MAX_TAG_LENGTH = 64


def normalize_tag(raw: str) -> str | None:
    """Lowercase, trim, collapse whitespace; empty → None."""
    tag = " ".join(raw.strip().lower().split())
    if not tag:
        return None
    if len(tag) > MAX_TAG_LENGTH:
        raise ValueError(f"tag exceeds {MAX_TAG_LENGTH} characters")
    return tag


def normalize_product_tags(raw: list[str] | None) -> list[str] | None:
    """Dedupe and normalize a tag list; ``None`` means leave tags unchanged."""
    if raw is None:
        return None
    seen: dict[str, None] = {}
    for item in raw:
        tag = normalize_tag(item)
        if tag is None:
            continue
        seen.setdefault(tag, None)
    if len(seen) > MAX_PRODUCT_TAGS:
        raise ValueError(f"at most {MAX_PRODUCT_TAGS} tags allowed")
    return list(seen.keys())
