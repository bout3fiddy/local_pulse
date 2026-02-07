"""Query builders for event, ticketing, and entity searches."""

from __future__ import annotations

import re

from apps.agent.search.models import SearchContext


def _normalize_parts(parts: list[str | None]) -> list[str]:
    cleaned: list[str] = []
    for part in parts:
        if not part:
            continue
        value = part.strip()
        if not value:
            continue
        cleaned.append(value)
    return cleaned


def _build_query(parts: list[str | None]) -> str | None:
    cleaned = _normalize_parts(parts)
    if not cleaned:
        return None
    return " ".join(cleaned)


def _unique_queries(queries: list[str | None]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for query in queries:
        if not query:
            continue
        key = query.lower().strip()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(query)
    return unique


def _dedupe_values(values: list[str]) -> list[str]:
    seen: set[str] = set()
    unique: list[str] = []
    for value in values:
        cleaned = value.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(cleaned)
    return unique


def _name_variants(value: str) -> list[str]:
    variants: list[str] = []
    cleaned = value.strip()
    if not cleaned:
        return variants
    if cleaned.startswith("@"):
        cleaned = cleaned[1:]
    variants.append(cleaned)
    for separator in (".", "_", "-"):
        if separator in cleaned:
            variants.append(cleaned.replace(separator, " "))
    return _dedupe_values(variants)


def build_event_queries(context: SearchContext) -> list[str]:
    """Build queries for event page discovery."""

    queries = [
        _build_query([context.event_name, context.venue_name, context.city, context.event_date]),
        _build_query([context.event_name, context.city, "event"]),
        _build_query([context.event_name, context.venue_name, "event"]),
        _build_query([context.event_name, context.city, "tickets"]),
    ]
    if not context.event_name and context.artists:
        variants = _name_variants(context.artists[0])
        artist_seed = variants[0] if variants else context.artists[0]
        queries.extend(
            [
                _build_query([artist_seed, context.venue_name, context.city, context.event_date]),
                _build_query([artist_seed, context.city, "event"]),
                _build_query([artist_seed, context.venue_name, "event"]),
            ]
        )
    return _unique_queries(queries)


def build_ticketing_queries(context: SearchContext) -> list[str]:
    """Build queries for ticketing page discovery."""

    queries = [
        _build_query([context.event_name, context.venue_name, context.city, "tickets"]),
        _build_query([context.event_name, context.city, "tickets"]),
        _build_query([context.event_name, "tickets"]),
    ]

    # If the caption explicitly mentions a ticketing platform but doesn't include a URL
    # ("Link in bio"), bias search toward that platform name.
    for hint in _extract_ticketing_platform_hints(context.instagram_caption):
        queries.extend(
            [
                _build_query([context.event_name, context.venue_name, context.city, hint]),
                _build_query([context.event_name, context.city, hint]),
                _build_query([context.event_name, hint]),
            ]
        )

    if not context.event_name and context.artists:
        variants = _name_variants(context.artists[0])
        artist_seed = variants[0] if variants else context.artists[0]
        queries.extend(
            [
                _build_query([artist_seed, context.venue_name, context.city, "tickets"]),
                _build_query([artist_seed, context.city, "tickets"]),
            ]
        )
    return _unique_queries(queries)


def build_entity_queries(context: SearchContext) -> list[str]:
    """Build queries for entity website discovery (artists/organizers)."""

    queries: list[str | None] = []
    seeds = _dedupe_values(context.artists + context.mentions + context.tagged_accounts)
    for seed in seeds:
        for variant in _name_variants(seed):
            queries.append(_build_query([variant, context.city, "official site"]))
            queries.append(_build_query([variant, "official site"]))
            queries.append(_build_query([variant, "website"]))
    return _unique_queries(queries)


_TICKETING_HINT_PATTERN = re.compile(
    r"(?:\btickets?\b|🎟️?)\s*(?:\bvia\b|\bon\b|\bat\b)\s+([^\n\r.!?]+)",
    re.IGNORECASE,
)
_MAX_TICKETING_PLATFORM_HINTS = 2


def _extract_ticketing_platform_hints(caption: str | None) -> list[str]:
    if not caption:
        return []
    hints: list[str] = []
    for match in _TICKETING_HINT_PATTERN.finditer(caption):
        raw = match.group(1).strip()
        if not raw:
            continue
        # Stop at common separators or "link in bio" style trailing text.
        for token in (" – ", " - ", " — ", "|", "(", "[", "{", "\n"):
            if token in raw:
                raw = raw.split(token, 1)[0].strip()
        cleaned = raw.strip(" :;,.!?\t\r\n")
        lowered = cleaned.lower()
        if not cleaned:
            continue
        if "link in bio" in lowered:
            cleaned = cleaned.split("link in bio", 1)[0].strip(" :;,.!?\t\r\n")
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in {"bio", "link"}:
            continue
        if key not in {h.lower() for h in hints}:
            hints.append(cleaned)
        if len(hints) >= _MAX_TICKETING_PLATFORM_HINTS:
            break
    return hints


__all__ = [
    "build_entity_queries",
    "build_event_queries",
    "build_ticketing_queries",
]
