"""Free-entry tag normalization for the new publish path.

The user submits free-form tags (anything they type into the form, or any
strings the CLI agent generates). The backend normalizes them deterministically:

    - trim whitespace
    - lowercase
    - collapse interior whitespace into single hyphens
    - drop empties
    - dedupe (case-insensitive, order-preserving)
    - cap at MAX_TAGS

The result is a flat list[str] suitable for ``events.tags TEXT[]``.

Why a single flat array (not genre/vibe/type buckets): the frontend already
merges everything into one row in ``EventPage.tsx:collectEventTags`` so the
user-visible distinction is artificial. One column keeps the schema, the
form, and the dedupe path simple.
"""

import re

# Cap chosen so the rendered tag chip row stays bounded; the event page
# clamps to 6 visible chips, so 20 leaves room for normalization-related
# fan-out without ever overflowing the row.
MAX_TAGS = 20

# Max characters per tag — anything longer is almost certainly noise.
MAX_TAG_LENGTH = 64

_WHITESPACE_RE = re.compile(r"\s+")
# Allowed characters in a normalized tag: lowercase letters, digits,
# hyphen, ampersand. Everything else gets stripped (covers punctuation,
# emoji, etc.).
_TAG_CHAR_RE = re.compile(r"[^a-z0-9&\-]")


def normalize_tag(raw: object) -> str | None:
    """Normalize a single tag string. Returns None if the tag is empty after cleaning."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raw = str(raw)
    trimmed = raw.strip().lower()
    if not trimmed:
        return None
    # Replace runs of whitespace with a single hyphen so multi-word tags
    # become deterministic slugs (e.g. "drum and bass" -> "drum-and-bass").
    hyphenated = _WHITESPACE_RE.sub("-", trimmed)
    cleaned = _TAG_CHAR_RE.sub("", hyphenated).strip("-")
    if not cleaned:
        return None
    return cleaned[:MAX_TAG_LENGTH]


def normalize_tags(tags: list[object] | None) -> list[str]:
    """Normalize a list of free-entry tags.

    Returns a deduped, capped, lowercase list. Order of first occurrence is
    preserved so the rendered tag row matches the user's original intent.
    """
    if not tags:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        normalized = normalize_tag(raw)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(normalized)
        if len(result) >= MAX_TAGS:
            break
    return result
