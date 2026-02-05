from apps.agent.cli import _normalize_candidates_payload


def test_normalize_candidates_payload_sets_candidate_type() -> None:
    candidates = [
        {"url": "https://example.com/event", "source": "exa"},
        {"url": "https://example.com/tickets", "candidate_type": "ticketing"},
    ]

    normalized = _normalize_candidates_payload(candidates, candidate_type="event")

    assert normalized[0]["candidate_type"] == "event"
    assert normalized[1]["candidate_type"] == "ticketing"


def test_normalize_candidates_payload_overrides_invalid_candidate_type() -> None:
    candidates = [
        {"url": "https://example.com/event", "candidate_type": "ticket"},
        {"url": "https://example.com/entity", "candidate_type": None},
    ]

    normalized = _normalize_candidates_payload(candidates, candidate_type="entity")

    assert normalized[0]["candidate_type"] == "entity"
    assert normalized[1]["candidate_type"] == "entity"


def test_normalize_candidates_payload_drops_missing_urls() -> None:
    candidates = [
        {"url": "https://example.com/event"},
        {"url": " "},
        {"title": "Missing"},
    ]

    normalized = _normalize_candidates_payload(candidates, candidate_type="event")

    assert len(normalized) == 1
    assert normalized[0]["url"] == "https://example.com/event"
