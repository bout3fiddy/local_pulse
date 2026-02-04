from __future__ import annotations

from apps.agent.search.models import SearchCandidate, SearchContext
from apps.agent.search.ranking import (
    rank_candidates,
    score_candidate,
    select_best_event_ticketing_pair,
)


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


def test_search_candidate_score_none_defaults_to_zero() -> None:
    candidate = SearchCandidate.model_validate(
        {
            "candidate_type": "event",
            "url": "https://example.com/event",
            "score": None,
        }
    )

    assert candidate.score == 0.0


def test_search_candidate_highlights_none_defaults_to_empty() -> None:
    candidate = SearchCandidate.model_validate(
        {
            "candidate_type": "event",
            "url": "https://example.com/event",
            "highlights": None,
        }
    )

    assert candidate.highlights == []


def test_search_candidate_evidence_null_fields_default() -> None:
    candidate = SearchCandidate.model_validate(
        {
            "candidate_type": "event",
            "url": "https://example.com/event",
            "evidence": {
                "matched_fields": None,
                "highlights": None,
                "score_components": None,
                "confidence": None,
                "low_confidence": None,
                "notes": None,
            },
        }
    )

    assert candidate.evidence
    assert candidate.evidence.matched_fields == []
    assert candidate.evidence.highlights == []
    assert candidate.evidence.score_components == {}
    assert candidate.evidence.confidence == 0.0
    assert candidate.evidence.low_confidence is True
    assert candidate.evidence.notes == []


def test_select_best_event_ticketing_pair_prefers_domain_match() -> None:
    event = SearchCandidate(
        candidate_type="event",
        url="https://parallel.am/events/the-sun",
        title="The Sun",
        domain="parallel.am",
    )
    best_ticket = SearchCandidate(
        candidate_type="ticketing",
        url="https://ticketswap.com/event/the-sun",
        title="The Sun tickets",
        domain="ticketswap.com",
        score=0.9,
    )
    domain_match = SearchCandidate(
        candidate_type="ticketing",
        url="https://parallel.am/tickets/the-sun",
        title="Tickets - The Sun",
        domain="parallel.am",
        score=0.8,
    )

    _, selected, notes = select_best_event_ticketing_pair(
        [event],
        [best_ticket, domain_match],
    )

    assert selected
    assert selected.url == domain_match.url
    assert "ticketing_domain_match" in notes


def test_select_best_event_ticketing_pair_prefers_title_overlap() -> None:
    event = SearchCandidate(
        candidate_type="event",
        url="https://example.com/events/summer-fest-2026",
        title="Summer Fest 2026",
    )
    best_ticket = SearchCandidate(
        candidate_type="ticketing",
        url="https://tickets.example.com/concert",
        title="Concert Tickets",
        score=0.9,
    )
    overlap_ticket = SearchCandidate(
        candidate_type="ticketing",
        url="https://tickets.example.com/summer-fest-2026",
        title="Summer Fest 2026 Tickets",
        score=0.8,
    )

    _, selected, notes = select_best_event_ticketing_pair(
        [event],
        [best_ticket, overlap_ticket],
    )

    assert selected
    assert selected.url == overlap_ticket.url
    assert "ticketing_title_overlap" in notes
