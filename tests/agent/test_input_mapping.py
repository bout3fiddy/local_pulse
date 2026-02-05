from __future__ import annotations

import pytest

from apps.agent.pipeline.input_mapping import build_upload_request_payload
from apps.agent.search.models import SearchCandidate, SearchContext


def test_build_upload_request_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    def _noop_validate(url: str, *, allow_local_urls: bool = False) -> str:
        return url

    monkeypatch.setattr(
        "apps.agent.pipeline.input_mapping.validate_url_safe",
        _noop_validate,
    )

    context = SearchContext(
        event_name="Dance Night",
        venue_name="Paradiso",
        city="Amsterdam",
        country="NL",
        instagram_caption="Join us for a night of house music",
        instagram_post_url="https://instagram.com/p/abc",
        caption_urls=["https://example.com/tickets"],
        hashtags=["#dance", "#amsterdam"],
        mentions=["paradiso"],
        tagged_accounts=["artist1", "artist2"],
        artists=["artist1", "artist2"],
        location_url="https://instagram.com/explore/locations/123/paradiso/",
    )

    event_candidate = SearchCandidate(
        candidate_type="event",
        url="https://paradiso.nl/events/dance-night",
        title="Dance Night at Paradiso",
    )
    ticketing_candidate = SearchCandidate(
        candidate_type="ticketing",
        url="https://ticketswap.com/event/dance-night",
        title="Tickets",
    )
    entity_candidate = SearchCandidate(
        candidate_type="entity",
        url="https://artist.example.com",
        title="Artist",
    )

    result = build_upload_request_payload(
        context=context,
        event_candidate=event_candidate,
        ticketing_candidate=ticketing_candidate,
        entity_candidates=[entity_candidate],
        venue_place_id="place-123",
        evidence_highlights=["Dance Night tickets available now"],
        candidate_urls=["https://example.com/lineup"],
    )
    payload = result.payload

    assert payload["ticketing_url"] == "https://ticketswap.com/event/dance-night"
    assert "https://paradiso.nl/events/dance-night" in payload["user_provided_urls"]
    assert "https://artist.example.com" in payload["user_provided_urls"]
    assert "https://example.com/tickets" in payload["user_provided_urls"]
    assert "https://example.com/lineup" in payload["user_provided_urls"]
    assert "https://instagram.com/explore/locations/123/paradiso/" not in payload[
        "user_provided_urls"
    ]
    assert payload["location_hint"] == "Paradiso, Amsterdam, NL"
    assert "Event:" in payload["extra_context"]
    assert "Lineup:" in payload["extra_context"]
    assert "Caption URLs:" in payload["extra_context"]
    assert "Social URLs:" in payload["extra_context"]
    assert "Mentions:" in payload["extra_context"]
    assert "Mention URLs:" in payload["extra_context"]
    assert "Tagged accounts:" in payload["extra_context"]
    assert "Tagged URLs:" in payload["extra_context"]
    assert "Hashtags:" in payload["extra_context"]
    assert "Caption:" in payload["extra_context"]
    assert "Join us for a night of house music" in payload["extra_context"]
    assert "Candidate URLs:" in payload["extra_context"]
    assert result.invalid_urls == []


def test_build_upload_request_payload_preserves_extra_context_tail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _noop_validate(url: str, *, allow_local_urls: bool = False) -> str:
        return url

    monkeypatch.setattr(
        "apps.agent.pipeline.input_mapping.validate_url_safe",
        _noop_validate,
    )

    tail_marker = "END_MARKER"
    long_caption = f"{'x' * 25000}{tail_marker}"
    context = SearchContext(
        event_name="Long Caption Event",
        city="Amsterdam",
        country="NL",
        instagram_caption=long_caption,
    )

    result = build_upload_request_payload(
        context=context,
        event_candidate=None,
        ticketing_candidate=None,
        entity_candidates=[],
        evidence_highlights=[],
        candidate_urls=[],
    )

    extra_context = result.payload["extra_context"]
    assert tail_marker in extra_context
