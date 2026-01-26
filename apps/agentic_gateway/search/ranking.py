"""Candidate ranking and evidence generation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from apps.agentic_gateway.search.constants import (
    AGGREGATOR_DOMAINS,
    DEFAULT_MAX_CANDIDATES,
    LOW_CONFIDENCE_THRESHOLD,
    SOCIAL_DOMAINS,
    TICKETING_DOMAINS,
)
from apps.agentic_gateway.search.exa_client import ExaSearchResult
from apps.agentic_gateway.search.models import (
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
    "score_candidate",
]
