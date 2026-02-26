"""Tests for shared provider candidate orchestration helpers."""

from __future__ import annotations

import pytest

from local_pulse.pipeline.enrichment.services.provider_candidate_orchestrator import (
    build_enrichment_payload,
    extract_entity_name,
    filter_confident_candidates,
    gather_candidate_payloads,
    replace_candidate,
    select_best_candidate,
)


def test_extract_entity_name_returns_trimmed_value() -> None:
    assert extract_entity_name({"name": "  Artist  "}) == "Artist"
    assert extract_entity_name({"name": ""}) is None
    assert extract_entity_name({"name": 123}) is None


@pytest.mark.asyncio
async def test_gather_candidate_payloads_filters_none() -> None:
    async def _fetch(candidate: dict[str, str]) -> dict[str, str] | None:
        if candidate["id"] == "skip":
            return None
        return {"id": candidate["id"]}

    payloads = await gather_candidate_payloads(
        [{"id": "one"}, {"id": "skip"}, {"id": "two"}],
        _fetch,
    )
    assert payloads == [{"id": "one"}, {"id": "two"}]


def test_filter_confident_candidates_applies_predicate() -> None:
    payloads = [{"match_score": 0.1}, {"match_score": 0.7}]
    confident = filter_confident_candidates(payloads, lambda payload: payload["match_score"] > 0.5)
    assert confident == [{"match_score": 0.7}]


def test_select_best_candidate_prefers_identifier_then_score() -> None:
    payloads = [
        {"id": "a", "match_score": 0.2},
        {"id": "b", "match_score": 0.9},
    ]
    assert (
        select_best_candidate(
            payloads,
            preferred_identifier="a",
            identifier_key="id",
        )["id"]
        == "a"
    )
    assert (
        select_best_candidate(
            payloads,
            preferred_identifier="missing",
            identifier_key="id",
        )["id"]
        == "b"
    )


def test_replace_candidate_swaps_matching_entry() -> None:
    payloads = [{"user_id": "1", "match_score": 0.4}, {"user_id": "2", "match_score": 0.6}]
    replacement = {"user_id": "2", "match_score": 0.95}
    updated = replace_candidate(payloads, replacement=replacement, identifier_key="user_id")
    assert updated == [{"user_id": "1", "match_score": 0.4}, {"user_id": "2", "match_score": 0.95}]


def test_build_enrichment_payload_sets_candidates_and_description() -> None:
    payload = {"id": "artist-1", "description": "Bio"}
    enrichment = build_enrichment_payload(
        provider_name="spotify",
        payload=payload,
        candidates=[payload],
    )
    assert enrichment.provider_name == "spotify"
    assert enrichment.description == "Bio"
    assert enrichment.provider_data["candidates"] == [payload]
