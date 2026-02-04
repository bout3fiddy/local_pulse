"""Candidate ranking and evidence generation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from apps.agent.search.constants import (
    AGGREGATOR_DOMAINS,
    DEFAULT_MAX_CANDIDATES,
    LOW_CONFIDENCE_THRESHOLD,
    SOCIAL_DOMAINS,
    TICKETING_DOMAINS,
)
from apps.agent.search.exa_client import ExaSearchResult
from apps.agent.search.models import (
    CandidateType,
    SearchCandidate,
    SearchContext,
    SearchEvidence,
)


@dataclass(frozen=True)
class RankingWeights:
    title: float = 0.35
    date: float = 0.2
    venue: float = 0.2
    city: float = 0.1
    artist: float = 0.1
    domain_bonus: float = 0.05
    aggregator_penalty: float = -0.25
    social_penalty: float = -0.2
    ticketing_bonus: float = 0.25


DEFAULT_WEIGHTS = RankingWeights()
DEFAULT_PAIR_SCORE_GAP = 0.15
DEFAULT_MIN_TITLE_OVERLAP = 0.2


def _normalize(text: str | None) -> str:
    if not text:
        return ""
    normalized = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def _domain_from_url(url: str) -> str | None:
    parsed = urlparse(url)
    host = parsed.netloc or parsed.path.split("/")[0]
    if not host:
        return None
    return host.lower().removeprefix("www.")


def _text_blob(candidate: SearchCandidate) -> str:
    parts = [candidate.title or "", " ".join(candidate.highlights or [])]
    return _normalize(" ".join(part for part in parts if part))


def _matches(needle: str | None, haystack: str) -> bool:
    if not needle:
        return False
    value = _normalize(needle)
    if not value:
        return False
    return value in haystack


def _match_any(values: list[str], haystack: str) -> bool:
    return any(_matches(value, haystack) for value in values)


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    normalized = _normalize(text)
    if not normalized:
        return set()
    return set(normalized.split())


def _overlap_score(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    overlap = left & right
    union = left | right
    return len(overlap) / max(1, len(union))


def _score_domain(
    domain: str | None, candidate_type: CandidateType, weights: RankingWeights
) -> tuple[float, list[str]]:
    if not domain:
        return 0.0, []
    notes: list[str] = []
    score = 0.0

    if domain in AGGREGATOR_DOMAINS:
        score += weights.aggregator_penalty
        notes.append("aggregator_domain")
    if domain in SOCIAL_DOMAINS:
        score += weights.social_penalty
        notes.append("social_domain")
    if candidate_type == "ticketing" and domain in TICKETING_DOMAINS:
        score += weights.ticketing_bonus
        notes.append("ticketing_domain")
    if domain not in AGGREGATOR_DOMAINS and domain not in SOCIAL_DOMAINS:
        score += weights.domain_bonus
    return score, notes


def score_candidate(
    candidate: SearchCandidate,
    context: SearchContext,
    *,
    candidate_type: CandidateType,
    weights: RankingWeights = DEFAULT_WEIGHTS,
) -> SearchCandidate:
    """Score a candidate against the context and attach evidence."""

    blob = _text_blob(candidate)
    matched_fields: list[str] = []
    score_components: dict[str, float] = {}

    score = 0.0

    if _matches(context.event_name, blob):
        score += weights.title
        matched_fields.append("title")
        score_components["title"] = weights.title

    if _matches(context.event_date, blob):
        score += weights.date
        matched_fields.append("date")
        score_components["date"] = weights.date

    if _matches(context.venue_name, blob):
        score += weights.venue
        matched_fields.append("venue")
        score_components["venue"] = weights.venue

    if _matches(context.city, blob):
        score += weights.city
        matched_fields.append("city")
        score_components["city"] = weights.city

    if context.artists and _match_any(context.artists, blob):
        score += weights.artist
        matched_fields.append("artist")
        score_components["artist"] = weights.artist

    domain = candidate.domain or _domain_from_url(candidate.url)
    domain_score, domain_notes = _score_domain(domain, candidate_type, weights)
    score += domain_score
    score_components["domain"] = domain_score

    confidence = max(0.0, min(1.0, score))
    evidence = SearchEvidence(
        matched_fields=matched_fields,
        domain=domain,
        highlights=candidate.highlights,
        score_components=score_components,
        confidence=confidence,
        low_confidence=confidence < LOW_CONFIDENCE_THRESHOLD,
        notes=domain_notes,
    )

    return candidate.model_copy(
        update={
            "score": confidence,
            "domain": domain,
            "evidence": evidence,
        }
    )


def rank_candidates(
    candidates: list[SearchCandidate],
    context: SearchContext,
    *,
    candidate_type: CandidateType,
    weights: RankingWeights = DEFAULT_WEIGHTS,
    limit: int = DEFAULT_MAX_CANDIDATES,
) -> list[SearchCandidate]:
    scored = [
        score_candidate(candidate, context, candidate_type=candidate_type, weights=weights)
        for candidate in candidates
    ]
    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:limit]


def select_best_event_ticketing_pair(
    event_candidates: list[SearchCandidate],
    ticketing_candidates: list[SearchCandidate],
    *,
    max_score_gap: float = DEFAULT_PAIR_SCORE_GAP,
    min_title_overlap: float = DEFAULT_MIN_TITLE_OVERLAP,
) -> tuple[SearchCandidate | None, SearchCandidate | None, list[str]]:
    if not event_candidates:
        return None, ticketing_candidates[0] if ticketing_candidates else None, []

    event = event_candidates[0]
    if not ticketing_candidates:
        return event, None, []

    best = ticketing_candidates[0]
    best_score = best.score
    notes: list[str] = []

    if event.domain:
        domain_match = next(
            (candidate for candidate in ticketing_candidates if candidate.domain == event.domain),
            None,
        )
        if (
            domain_match
            and domain_match is not best
            and domain_match.score >= best_score - max_score_gap
        ):
            notes.append("ticketing_domain_match")
            return event, domain_match, notes

    event_tokens = _tokenize(event.title)
    if event_tokens:
        best_overlap = 0.0
        overlap_candidate: SearchCandidate | None = None
        for candidate in ticketing_candidates:
            overlap = _overlap_score(event_tokens, _tokenize(candidate.title))
            if overlap > best_overlap:
                best_overlap = overlap
                overlap_candidate = candidate
        if (
            overlap_candidate
            and overlap_candidate is not best
            and best_overlap >= min_title_overlap
            and overlap_candidate.score >= best_score - max_score_gap
        ):
            notes.append("ticketing_title_overlap")
            return event, overlap_candidate, notes

    return event, best, notes


def rank_candidates_batch(
    *,
    event_candidates: list[SearchCandidate],
    ticketing_candidates: list[SearchCandidate],
    entity_candidates: list[SearchCandidate],
    context: SearchContext,
    limit: int = DEFAULT_MAX_CANDIDATES,
) -> dict[str, object]:
    ranked_event = rank_candidates(
        event_candidates,
        context,
        candidate_type="event",
        limit=limit,
    )
    ranked_ticketing = rank_candidates(
        ticketing_candidates,
        context,
        candidate_type="ticketing",
        limit=limit,
    )
    ranked_entity = rank_candidates(
        entity_candidates,
        context,
        candidate_type="entity",
        limit=limit,
    )
    selected_event, selected_ticketing, notes = select_best_event_ticketing_pair(
        ranked_event,
        ranked_ticketing,
    )
    selected_entities = ranked_entity[:3]
    return {
        "ranked": {
            "event": ranked_event,
            "ticketing": ranked_ticketing,
            "entity": ranked_entity,
        },
        "selected": {
            "event": selected_event,
            "ticketing": selected_ticketing,
            "entities": selected_entities,
        },
        "selection_notes": notes,
    }


def candidates_from_exa(
    results: list[ExaSearchResult], candidate_type: CandidateType
) -> list[SearchCandidate]:
    candidates: list[SearchCandidate] = []
    for result in results:
        url = result.url
        if not url:
            continue
        candidates.append(
            SearchCandidate(
                candidate_type=candidate_type,
                url=url,
                title=result.title,
                domain=_domain_from_url(url),
                published_at=result.published_date,
                highlights=result.highlights or [],
                source="exa",
            )
        )
    return candidates


__all__ = [
    "RankingWeights",
    "candidates_from_exa",
    "rank_candidates",
    "rank_candidates_batch",
    "score_candidate",
    "select_best_event_ticketing_pair",
]
