"""
Slug Service - URL-friendly slug generation and collision resolution.

Pure functions for creating slugs from text and resolving slug collisions
when multiple events share the same title and city.
"""

import logging
import re
import unicodedata
from typing import Any

from apps.shared.constants import (
    HEX_ID_LENGTH,
    MAX_SLUG_SUFFIX_ATTEMPTS,
    SLUG_MIN_PARTS,
    SLUG_MIN_PARTS_WITH_COUNTER,
)

logger = logging.getLogger(__name__)

__all__ = ["create_slug", "compute_resolved_slugs", "parse_event_slug"]

UUID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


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


def compute_resolved_slugs(
    events: Any,
) -> tuple[dict[str, str], dict[tuple[str | None, str], list[str]]]:
    """
    Compute collision-resolved slugs for all events.

    When multiple events share the same title and city, their slugs are made
    unique by appending a poster_id suffix (e.g., "event-title-12345678").
    This ensures each event has a unique URL path.

    @type events: list
    @param events: List of event summary objects with poster_id, title, venue_city

    @rtype: tuple[dict[str, str], dict[tuple[str | None, str], list[str]]]
    @return: Tuple of (resolved_slugs dict, slug_usage dict)
        - resolved_slugs: Dictionary mapping poster_id -> resolved event slug
        - slug_usage: Dictionary mapping (city_slug, event_slug) -> list of poster_ids
    """
    # Key: (city_slug, event_slug) tuple, Value: list of poster_ids using this slug
    slug_usage: dict[tuple[str | None, str], list[str]] = {}
    # Map poster_id -> resolved event slug
    resolved_slugs: dict[str, str] = {}

    for event in events:
        # Generate base slug from title
        event_slug = create_slug(event.title)
        city_slug = None

        # Extract city slug if available
        if event.venue_city:
            city_slug = create_slug(event.venue_city)

        # Check for slug collision
        slug_key = (city_slug, event_slug)
        if slug_key in slug_usage:
            # Collision detected - append poster_id suffix for uniqueness
            slug_usage[slug_key].append(event.poster_id)

            # Generate unique slug by appending poster_id suffix
            poster_suffix = event.poster_id[:8]
            event_slug_unique = f"{event_slug}-{poster_suffix}"
            unique_slug_key = (city_slug, event_slug_unique)
            suffix_counter = 1

            # If the unique slug is also taken (rare but possible), append counter
            while unique_slug_key in slug_usage:
                event_slug_unique = f"{event_slug}-{poster_suffix}-{suffix_counter}"
                unique_slug_key = (city_slug, event_slug_unique)
                suffix_counter += 1
                if suffix_counter > MAX_SLUG_SUFFIX_ATTEMPTS:  # Safety limit
                    logger.error(
                        f"Unable to generate unique slug after 1000 attempts for "
                        f"poster_id {event.poster_id}. This should never happen."
                    )
                    raise RuntimeError(f"Failed to generate unique slug for {event.poster_id}")

            # Track the unique slug
            slug_key = unique_slug_key
            slug_usage[slug_key] = [event.poster_id]
        else:
            # First use of this slug combination
            slug_usage[slug_key] = [event.poster_id]
            event_slug_unique = event_slug

        # Store resolved slug for this poster_id
        resolved_slugs[event.poster_id] = event_slug_unique

    return resolved_slugs, slug_usage


def parse_event_slug(event_slug: str) -> tuple[str, str | None]:
    """
    Parse an event slug into base slug and optional poster_id suffix.

    Handles slugs with collision suffixes:
    - base-slug-12345678
    - base-slug-12345678-1

    @param event_slug: URL slug segment for the event
    @return: Tuple of (base_event_slug, poster_id_suffix or None)
    """
    base_slug = event_slug
    poster_suffix = None

    if "--" in event_slug:
        base_slug, candidate = event_slug.rsplit("--", 1)
        if _is_uuid(candidate):
            return base_slug, candidate

    if "-" not in event_slug:
        return base_slug, poster_suffix

    parts = event_slug.split("-")

    if len(parts) >= SLUG_MIN_PARTS_WITH_COUNTER and parts[-1].isdigit():
        candidate = parts[-2]
        if _is_hex_suffix(candidate):
            poster_suffix = candidate
            base_slug = "-".join(parts[:-2])
            return base_slug, poster_suffix

    if len(parts) >= SLUG_MIN_PARTS:
        candidate = parts[-1]
        if _is_hex_suffix(candidate):
            poster_suffix = candidate
            base_slug = "-".join(parts[:-1])

    return base_slug, poster_suffix


def _is_hex_suffix(value: str) -> bool:
    if len(value) != HEX_ID_LENGTH:
        return False
    return all(char in "0123456789abcdef" for char in value.lower())


def _is_uuid(value: str) -> bool:
    return UUID_PATTERN.fullmatch(value) is not None
