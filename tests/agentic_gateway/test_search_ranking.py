from __future__ import annotations

from apps.agentic_gateway.search.models import SearchCandidate, SearchContext
from apps.agentic_gateway.search.ranking import rank_candidates, score_candidate


def test_rank_candidates_prefers_non_aggregator() -> None:
    context = SearchContext(event_name="Dance Night", venue_name="Paradiso", city="Amsterdam")

    aggregator = SearchCandidate(
        candidate_type="event",
        url="https://eventbrite.com/e/dance-night",
        title="Dance Night",
        highlights=["Dance Night in Amsterdam"],
    )
    official = SearchCandidate(
        candidate_type="event",
        url="https://paradiso.nl/events/dance-night",
        title="Dance Night at Paradiso",
        highlights=["Paradiso Amsterdam"],
    )

    ranked = rank_candidates([aggregator, official], context, candidate_type="event")
    assert ranked[0].url == official.url
    assert ranked[0].evidence
    assert ranked[0].evidence.low_confidence is False


def test_ticketing_domain_bonus_marks_note() -> None:
    context = SearchContext(event_name="Dance Night", venue_name="Paradiso")
    candidate = SearchCandidate(
        candidate_type="ticketing",
        url="https://ticketswap.com/event/dance-night",
        title="Dance Night tickets",
    )

    scored = score_candidate(candidate, context, candidate_type="ticketing")
    assert scored.evidence
    assert "ticketing_domain" in scored.evidence.notes


def test_low_confidence_when_no_match() -> None:
    context = SearchContext(event_name="Dance Night")
    candidate = SearchCandidate(
        candidate_type="event",
        url="https://example.com/other",
        title="Other Event",
    )

    scored = score_candidate(candidate, context, candidate_type="event")
    assert scored.evidence
    assert scored.evidence.low_confidence is True
