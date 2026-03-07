"""Intent extraction for search queries (language-agnostic SearchPlan).

This intentionally avoids language-specific keywords ("tonight", "weekend", ...).
Instead, it extracts structured filters by matching query tokens against a DB-derived
dictionary of known cities, venues, event types, and genre tags.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from local_pulse.public_runtime.services.search_dictionary_service import (
    SearchDictionary,
    SearchPhrase,
)
from local_pulse.public_runtime.utils.search_text import normalize_search_text, tokenize_search_text


@dataclass(frozen=True)
class SearchPlanFilters:
    city: str | None = None
    venue: str | None = None
    event_type: str | None = None
    genre_tags: tuple[str, ...] = ()

    def has_any(self) -> bool:
        return bool(self.city or self.venue or self.event_type or self.genre_tags)


@dataclass(frozen=True)
class SearchPlan:
    raw_query: str
    residual_query: str
    residual_query_normalized: str
    filters: SearchPlanFilters


@dataclass(frozen=True)
class _PhraseMatch:
    canonical: str
    start: int
    length: int


def _dedupe_preserve_order(values: Iterable[str]) -> tuple[str, ...]:
    deduped: list[str] = []
    seen: set[str] = set()
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return tuple(deduped)


class _PhraseExtractionEngine:
    def __init__(self, raw_tokens: list[str], normalized_tokens: list[str]) -> None:
        self._raw_tokens = raw_tokens
        self._normalized_tokens = normalized_tokens

    @classmethod
    def from_query(cls, query: str) -> _PhraseExtractionEngine:
        raw_tokens = tokenize_search_text(query)
        normalized_tokens = [normalize_search_text(token) for token in raw_tokens]

        aligned_raw: list[str] = []
        aligned_normalized: list[str] = []
        for raw, normalized in zip(raw_tokens, normalized_tokens, strict=True):
            if not raw or not normalized:
                continue
            aligned_raw.append(raw)
            aligned_normalized.append(normalized)

        return cls(raw_tokens=aligned_raw, normalized_tokens=aligned_normalized)

    def pop_first(self, phrases: Iterable[SearchPhrase]) -> str | None:
        match = self._find_first_match(phrases)
        if match is None:
            return None
        self._remove_match(match)
        return match.canonical

    def pop_all(self, phrases: Iterable[SearchPhrase], *, max_matches: int) -> tuple[str, ...]:
        if max_matches <= 0:
            return ()

        found: list[str] = []
        for phrase in phrases:
            if len(found) >= max_matches:
                break
            match = self._find_phrase_match(phrase)
            if match is None:
                continue
            self._remove_match(match)
            found.append(match.canonical)

        return _dedupe_preserve_order(found)

    def residual_query(self) -> str:
        return " ".join(token for token in self._raw_tokens if token)

    def residual_query_normalized(self) -> str:
        return " ".join(token for token in self._normalized_tokens if token)

    def _find_first_match(self, phrases: Iterable[SearchPhrase]) -> _PhraseMatch | None:
        for phrase in phrases:
            match = self._find_phrase_match(phrase)
            if match is not None:
                return match
        return None

    def _find_phrase_match(self, phrase: SearchPhrase) -> _PhraseMatch | None:
        phrase_tokens = phrase.tokens
        if not phrase_tokens:
            return None

        phrase_length = len(phrase_tokens)
        if phrase_length > len(self._normalized_tokens):
            return None

        for start in range(0, len(self._normalized_tokens) - phrase_length + 1):
            if self._normalized_tokens[start : start + phrase_length] == list(phrase_tokens):
                return _PhraseMatch(
                    canonical=phrase.canonical,
                    start=start,
                    length=phrase_length,
                )
        return None

    def _remove_match(self, match: _PhraseMatch) -> None:
        for index in range(match.start, match.start + match.length):
            self._raw_tokens[index] = ""
            self._normalized_tokens[index] = ""


def extract_search_plan(query: str, dictionary: SearchDictionary) -> SearchPlan:
    raw_query = query.strip()
    extraction_engine = _PhraseExtractionEngine.from_query(raw_query)

    venue = extraction_engine.pop_first(dictionary.venues)
    city = extraction_engine.pop_first(dictionary.cities)
    event_type = extraction_engine.pop_first(dictionary.event_types)
    genre_tags = extraction_engine.pop_all(dictionary.genres, max_matches=3)

    residual_raw = extraction_engine.residual_query()
    residual_norm = extraction_engine.residual_query_normalized()

    return SearchPlan(
        raw_query=raw_query,
        residual_query=residual_raw,
        residual_query_normalized=residual_norm,
        filters=SearchPlanFilters(
            city=city,
            venue=venue,
            event_type=event_type,
            genre_tags=genre_tags,
        ),
    )


__all__ = ["SearchPlan", "SearchPlanFilters", "extract_search_plan"]
