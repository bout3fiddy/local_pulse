"""Query builders for event, ticketing, and entity searches."""

from __future__ import annotations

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


__all__ = [
    "build_entity_queries",
    "build_event_queries",
    "build_ticketing_queries",
]
