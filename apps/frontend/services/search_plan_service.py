"""Intent extraction for search queries (language-agnostic SearchPlan).

This intentionally avoids language-specific keywords ("tonight", "weekend", ...).
Instead, it extracts structured filters by matching query tokens against a DB-derived
dictionary of known cities, venues, event types, and genre tags.
"""

from __future__ import annotations

from dataclasses import dataclass

from apps.frontend.services.search_dictionary_service import SearchDictionary
from apps.frontend.utils.search_text import normalize_search_text, tokenize_search_text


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


def _find_span(tokens: list[str], phrase_tokens: tuple[str, ...]) -> int | None:
    if not phrase_tokens:
        return None
    plen = len(phrase_tokens)
    if plen > len(tokens):
        return None

    for start in range(0, len(tokens) - plen + 1):
        if tokens[start : start + plen] == list(phrase_tokens):
            return start
    return None


def _remove_span(
    raw_tokens: list[str],
    norm_tokens: list[str],
    *,
    start: int,
    length: int,
) -> None:
    for i in range(start, start + length):
        raw_tokens[i] = ""
        norm_tokens[i] = ""


def _pop_first_phrase(
    raw_tokens: list[str],
    norm_tokens: list[str],
    phrases,
) -> str | None:
    for phrase in phrases:
        start = _find_span(norm_tokens, phrase.tokens)
        if start is None:
            continue
        _remove_span(raw_tokens, norm_tokens, start=start, length=len(phrase.tokens))
        return phrase.canonical
    return None


def _pop_all_phrases(
    raw_tokens: list[str],
    norm_tokens: list[str],
    phrases,
    *,
    max_matches: int,
) -> tuple[str, ...]:
    found: list[str] = []
    if max_matches <= 0:
        return ()

    for phrase in phrases:
        if len(found) >= max_matches:
            break
        start = _find_span(norm_tokens, phrase.tokens)
        if start is None:
            continue
        _remove_span(raw_tokens, norm_tokens, start=start, length=len(phrase.tokens))
        found.append(phrase.canonical)

    # Dedupe while preserving order.
    deduped: list[str] = []
    seen: set[str] = set()
    for value in found:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return tuple(deduped)


def extract_search_plan(query: str, dictionary: SearchDictionary) -> SearchPlan:
    raw_query = query.strip()

    # Tokenize "raw" first so residual retains diacritics and user casing, while matching uses
    # normalized tokens.
    raw_tokens = tokenize_search_text(raw_query)
    norm_tokens = [normalize_search_text(token) for token in raw_tokens]

    # Remove empties (rare, but avoid skewing spans).
    aligned_raw: list[str] = []
    aligned_norm: list[str] = []
    for raw, norm in zip(raw_tokens, norm_tokens, strict=True):
        if not raw or not norm:
            continue
        aligned_raw.append(raw)
        aligned_norm.append(norm)

    raw_tokens = aligned_raw
    norm_tokens = aligned_norm

    venue = _pop_first_phrase(raw_tokens, norm_tokens, dictionary.venues)
    city = _pop_first_phrase(raw_tokens, norm_tokens, dictionary.cities)
    event_type = _pop_first_phrase(raw_tokens, norm_tokens, dictionary.event_types)
    genre_tags = _pop_all_phrases(raw_tokens, norm_tokens, dictionary.genres, max_matches=3)

    residual_raw = " ".join(token for token in raw_tokens if token)
    residual_norm = " ".join(token for token in norm_tokens if token)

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
