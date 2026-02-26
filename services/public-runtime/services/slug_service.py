"""
Slug Service - URL-friendly slug generation and parsing.

Pure functions for creating slugs from text and parsing event slug suffixes.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from local_pulse.shared.constants import HEX_ID_LENGTH, SLUG_MIN_PARTS, SLUG_MIN_PARTS_WITH_COUNTER

__all__ = [
    "EventSlugParts",
    "create_slug",
    "is_slug_match",
    "normalize_slug_candidate",
    "parse_event_slug",
]

UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class EventSlugParts:
    """Domain object for parsed event-slug components."""

    base_slug: str
    poster_suffix: str | None = None


def create_slug(text: str, max_length: int = 50) -> str:
    """
    Create URL-friendly slug from text.

    Converts text to lowercase, handles Unicode characters through transliteration,
    replaces spaces with hyphens. Supports non-Latin scripts by keeping Unicode
    characters when transliteration is not possible.

    @type text: str
    @param text: Text to convert to slug

    @type max_length: int
    @param max_length: Maximum length of slug (default: 50)

    @rtype: str
    @return: URL-friendly slug
    """
    if not text:
        return ""

    # Normalize Unicode to composed form first (NFC)
    text = unicodedata.normalize("NFC", text)

    # Convert to lowercase
    text = text.lower()

    # Try transliteration for common diacritics (NFKD decomposition)
    # This handles é -> e, ü -> u, etc.
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_attempt = decomposed.encode("ascii", "ignore").decode("ascii")

    # If ASCII transliteration produces a reasonable result, use it
    # Otherwise, keep Unicode characters (for CJK, Arabic, etc.)
    if len(ascii_attempt) >= len(text) * 0.5:  # At least 50% survived
        text = ascii_attempt
    else:
        # Keep Unicode but remove combining marks
        text = "".join(char for char in decomposed if not unicodedata.combining(char))

    # Replace spaces, underscores, and common separators with hyphens
    text = re.sub(r"[\s_\-–—]+", "-", text)

    # Remove characters that are problematic in URLs
    # Keep: alphanumeric (any script), hyphens
    # This regex keeps Unicode letters and numbers, not just ASCII
    text = re.sub(r"[^\w\-]", "", text, flags=re.UNICODE)

    # Replace multiple hyphens with single hyphen
    text = re.sub(r"-+", "-", text)

    # Remove leading/trailing hyphens
    text = text.strip("-")

    # Truncate to max_length (character-wise, not byte-wise)
    if len(text) > max_length:
        text = text[:max_length].rstrip("-")

    return text


def parse_event_slug(event_slug: str) -> tuple[str, str | None]:
    """
    Parse an event slug into base slug and optional poster_id suffix.

    Handles slugs with collision suffixes:
    - base-slug-12345678
    - base-slug-12345678-1

    @param event_slug: URL slug segment for the event
    @return: Tuple of (base_event_slug, poster_id_suffix or None)
    """
    parts = _parse_event_slug_parts(event_slug)
    return parts.base_slug, parts.poster_suffix


def normalize_slug_candidate(value: str | None) -> str:
    """Normalize free-form text into a comparable slug token."""
    if not isinstance(value, str):
        return ""
    return create_slug(value.strip())


def is_slug_match(value: str | None, expected_slug: str) -> bool:
    """Compare text against a slug candidate using shared normalization."""
    normalized_expected = normalize_slug_candidate(expected_slug)
    if not normalized_expected:
        return False
    return normalize_slug_candidate(value) == normalized_expected


def _parse_event_slug_parts(event_slug: str) -> EventSlugParts:
    base_slug = event_slug
    poster_suffix = None

    if "--" in event_slug:
        base_slug, candidate = event_slug.rsplit("--", 1)
        if _is_uuid(candidate):
            return EventSlugParts(base_slug=base_slug, poster_suffix=candidate)

    if "-" not in event_slug:
        return EventSlugParts(base_slug=base_slug, poster_suffix=poster_suffix)

    parts = event_slug.split("-")

    if len(parts) >= SLUG_MIN_PARTS_WITH_COUNTER and parts[-1].isdigit():
        candidate = parts[-2]
        if _is_hex_suffix(candidate):
            poster_suffix = candidate
            base_slug = "-".join(parts[:-2])
            return EventSlugParts(base_slug=base_slug, poster_suffix=poster_suffix)

    if len(parts) >= SLUG_MIN_PARTS:
        candidate = parts[-1]
        if _is_hex_suffix(candidate):
            poster_suffix = candidate
            base_slug = "-".join(parts[:-1])

    return EventSlugParts(base_slug=base_slug, poster_suffix=poster_suffix)


def _is_hex_suffix(value: str) -> bool:
    if len(value) != HEX_ID_LENGTH:
        return False
    return all(char in "0123456789abcdef" for char in value.lower())


def _is_uuid(value: str) -> bool:
    return UUID_PATTERN.fullmatch(value) is not None
