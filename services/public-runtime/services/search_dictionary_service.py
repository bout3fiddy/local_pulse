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
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from local_pulse.public_runtime.repositories.event_query_repository import EventQueryRepository
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.public_runtime.utils.search_text import normalize_search_text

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


CategoryValueExtractor = Callable[[Mapping[str, Any]], tuple[str, ...]]


@dataclass(frozen=True)
class DictionaryCategorySpec:
    key: str
    output_field: str
    extractor: CategoryValueExtractor


def _extract_single_blob_value(blob: Mapping[str, Any], *, key: str) -> tuple[str, ...]:
    value = _as_nonempty_str(blob.get(key))
    return (value,) if value else ()


def _extract_city_values(blob: Mapping[str, Any]) -> tuple[str, ...]:
    return _extract_single_blob_value(blob, key="venue_city")


def _extract_venue_values(blob: Mapping[str, Any]) -> tuple[str, ...]:
    return _extract_single_blob_value(blob, key="venue_name")


def _extract_event_type_values(blob: Mapping[str, Any]) -> tuple[str, ...]:
    return _extract_single_blob_value(blob, key="event_type")


def _extract_genre_values(blob: Mapping[str, Any]) -> tuple[str, ...]:
    genre_tags = blob.get("genre_tags")
    if not isinstance(genre_tags, list):
        return ()
    return tuple(tag_value for tag in genre_tags if (tag_value := _as_nonempty_str(tag)))


DICTIONARY_CATEGORY_SPECS: tuple[DictionaryCategorySpec, ...] = (
    DictionaryCategorySpec(key="city", output_field="cities", extractor=_extract_city_values),
    DictionaryCategorySpec(key="venue", output_field="venues", extractor=_extract_venue_values),
    DictionaryCategorySpec(
        key="event_type",
        output_field="event_types",
        extractor=_extract_event_type_values,
    ),
    DictionaryCategorySpec(key="genre", output_field="genres", extractor=_extract_genre_values),
)


def _build_term_counters(rows: list[Mapping[str, Any]]) -> dict[str, Counter[str]]:
    term_counters = {spec.key: Counter() for spec in DICTIONARY_CATEGORY_SPECS}
    canonical_variants: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)

    def _add_variant(category_key: str, canonical: str) -> None:
        normalized = normalize_search_text(html.unescape(canonical))
        if not normalized:
            return
        canonical_variants[(category_key, normalized)][canonical] += 1

    for row in rows:
        blob = _parse_search_blob(row)
        if not blob:
            continue
        for spec in DICTIONARY_CATEGORY_SPECS:
            for value in spec.extractor(blob):
                _add_variant(spec.key, value)

    for (category_key, _normalized), variants in canonical_variants.items():
        canonical = variants.most_common(1)[0][0]
        # Count all normalized variants toward term popularity. We still pick a single
        # canonical display label, but popularity should reflect total occurrences.
        term_counters[category_key][canonical] += sum(variants.values())

    return term_counters


def _build_dictionary_from_counters(
    term_counters: Mapping[str, Counter[str]],
) -> SearchDictionary:
    phrase_sets: dict[str, tuple[SearchPhrase, ...]] = {}
    for spec in DICTIONARY_CATEGORY_SPECS:
        top_terms = _choose_top_terms(term_counters[spec.key], MAX_DICTIONARY_TERMS_PER_CATEGORY)
        phrase_sets[spec.output_field] = _build_phrase_set(top_terms)

    return SearchDictionary(
        cities=phrase_sets["cities"],
        venues=phrase_sets["venues"],
        event_types=phrase_sets["event_types"],
        genres=phrase_sets["genres"],
    )


def build_search_dictionary_from_rows(rows: list[Mapping[str, Any]]) -> SearchDictionary:
    term_counters = _build_term_counters(rows)
    return _build_dictionary_from_counters(term_counters)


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
