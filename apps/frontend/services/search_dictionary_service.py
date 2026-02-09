"""DB-derived search dictionary with TTL caching.

This powers language-agnostic intent extraction by matching against values already
present in the database (cities, venues, event types, genres).
"""

from __future__ import annotations

import asyncio
import html
import logging
import time
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from apps.frontend.repositories.event_query_repository import EventQueryRepository
from apps.frontend.utils.json_utils import parse_json_field
from apps.frontend.utils.search_text import normalize_search_text

logger = logging.getLogger(__name__)

DEFAULT_SEARCH_DICTIONARY_TTL_SECONDS = 10 * 60
MAX_DICTIONARY_TERMS_PER_CATEGORY = 2500


@dataclass(frozen=True)
class SearchPhrase:
    normalized: str
    tokens: tuple[str, ...]
    canonical: str


@dataclass(frozen=True)
class SearchDictionary:
    cities: tuple[SearchPhrase, ...]
    venues: tuple[SearchPhrase, ...]
    event_types: tuple[SearchPhrase, ...]
    genres: tuple[SearchPhrase, ...]

    def is_empty(self) -> bool:
        return not (self.cities or self.venues or self.event_types or self.genres)


def _choose_top_terms(counter_by_term: Counter[str], limit: int) -> list[str]:
    # Most common first; tie-break by shorter labels (UI-friendly) then alpha.
    return sorted(
        counter_by_term.keys(),
        key=lambda value: (-counter_by_term[value], len(value), value.lower()),
    )[:limit]


def _build_phrase_set(values: list[str]) -> tuple[SearchPhrase, ...]:
    phrases: list[SearchPhrase] = []
    for canonical in values:
        normalized = normalize_search_text(html.unescape(canonical))
        if not normalized:
            continue
        tokens = tuple(normalized.split())
        if not tokens:
            continue
        phrases.append(SearchPhrase(normalized=normalized, tokens=tokens, canonical=canonical))

    # Prefer longer phrases to avoid substring/partial matches (e.g., "de sering" > "sering").
    phrases.sort(key=lambda phrase: (len(phrase.tokens), len(phrase.normalized)), reverse=True)
    return tuple(phrases)


def _parse_search_blob(row: Mapping[str, Any]) -> dict[str, Any] | None:
    blob = parse_json_field(row.get("search_blob"))
    return blob if isinstance(blob, dict) else None


def _as_nonempty_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value else None


def build_search_dictionary_from_rows(rows: list[Mapping[str, Any]]) -> SearchDictionary:
    city_counts: Counter[str] = Counter()
    venue_counts: Counter[str] = Counter()
    event_type_counts: Counter[str] = Counter()
    genre_counts: Counter[str] = Counter()

    # Track canonical variants by normalized key so we can pick the most frequent DB value.
    canonical_variants: dict[str, Counter[str]] = defaultdict(Counter)

    def _add_variant(category_prefix: str, canonical: str) -> None:
        normalized = normalize_search_text(html.unescape(canonical))
        if not normalized:
            return
        canonical_variants[f"{category_prefix}:{normalized}"][canonical] += 1

    for row in rows:
        blob = _parse_search_blob(row)
        if not blob:
            continue

        city = _as_nonempty_str(blob.get("venue_city"))
        if city:
            _add_variant("city", city)

        venue = _as_nonempty_str(blob.get("venue_name"))
        if venue:
            _add_variant("venue", venue)

        event_type = _as_nonempty_str(blob.get("event_type"))
        if event_type:
            _add_variant("event_type", event_type)

        genre_tags = blob.get("genre_tags")
        if isinstance(genre_tags, list):
            for tag in genre_tags:
                tag_value = _as_nonempty_str(tag)
                if tag_value:
                    _add_variant("genre", tag_value)

    # Pick the most frequent canonical DB value for each normalized term.
    for key, variants in canonical_variants.items():
        category = key.split(":", 1)[0]
        canonical = variants.most_common(1)[0][0]
        # Count all normalized variants toward term popularity. We still pick a single
        # canonical display label, but popularity should reflect total occurrences.
        total_count = sum(variants.values())
        if category == "city":
            city_counts[canonical] += total_count
        elif category == "venue":
            venue_counts[canonical] += total_count
        elif category == "event_type":
            event_type_counts[canonical] += total_count
        elif category == "genre":
            genre_counts[canonical] += total_count

    cities = _build_phrase_set(_choose_top_terms(city_counts, MAX_DICTIONARY_TERMS_PER_CATEGORY))
    venues = _build_phrase_set(_choose_top_terms(venue_counts, MAX_DICTIONARY_TERMS_PER_CATEGORY))
    event_types = _build_phrase_set(
        _choose_top_terms(event_type_counts, MAX_DICTIONARY_TERMS_PER_CATEGORY)
    )
    genres = _build_phrase_set(_choose_top_terms(genre_counts, MAX_DICTIONARY_TERMS_PER_CATEGORY))

    return SearchDictionary(cities=cities, venues=venues, event_types=event_types, genres=genres)


class SearchDictionaryService:
    """Cache a DB-derived SearchDictionary in-memory with TTL."""

    def __init__(
        self,
        event_queries: EventQueryRepository,
        *,
        ttl_seconds: int = DEFAULT_SEARCH_DICTIONARY_TTL_SECONDS,
    ) -> None:
        self._event_queries = event_queries
        self._ttl_seconds = ttl_seconds
        self._lock = asyncio.Lock()
        self._cached: SearchDictionary | None = None
        self._cached_at_monotonic: float | None = None

    def _is_cache_valid(self) -> bool:
        if self._cached is None or self._cached_at_monotonic is None:
            return False
        return (time.monotonic() - self._cached_at_monotonic) < self._ttl_seconds

    async def get_dictionary(self) -> SearchDictionary:
        if self._is_cache_valid():
            return self._cached  # type: ignore[return-value]

        async with self._lock:
            if self._is_cache_valid():
                return self._cached  # type: ignore[return-value]

            rows = await self._event_queries.fetch_filter_rows()
            dictionary = build_search_dictionary_from_rows(rows)
            self._cached = dictionary
            self._cached_at_monotonic = time.monotonic()
            logger.debug(
                "SearchDictionary refreshed: cities=%s venues=%s event_types=%s genres=%s",
                len(dictionary.cities),
                len(dictionary.venues),
                len(dictionary.event_types),
                len(dictionary.genres),
            )
            return dictionary


__all__ = [
    "SearchDictionary",
    "SearchDictionaryService",
    "SearchPhrase",
    "build_search_dictionary_from_rows",
]
