"""
Tests for event analysis utilities.

Purpose:
    Validate the behaviour of event-type detection and dynamic entity
    limit management. Ensures caching works, JSON parsing is defensive,
    and prioritisation respects event-specific ordering heuristics.
"""

from dataclasses import dataclass
from typing import List

import pytest

from de_onderbuik.enrichment.event_analysis import (
    DynamicEntityLimitManager,
    EventTypeDetector,
    EventTypeResult,
)
from de_onderbuik.enrichment.contracts import EntityData


@dataclass
class FakeClient:
    """Simple fake OpenRouter client for tests."""

    responses: List[str]
    call_count: int = 0

    def generate_text(self, *_args, **_kwargs) -> str:
        self.call_count += 1
        if self.responses:
            return self.responses.pop(0)
        return ""


def test_event_type_detector_parses_json_confidently():
    """Ensure JSON payloads are parsed into EventTypeResult instances."""

    payload = (
        '{"event_type": "art_exhibition", "confidence": 0.83, '
        '"reasoning": "Poster features illustrators", "primary_focus": "Illustration market"}'
    )
    detector = EventTypeDetector(FakeClient([payload]))

    result = detector.detect_event_type("ILLUSTRATIEMARKT", "Poster depicts art stands")

    assert result == EventTypeResult(
        event_type="art_exhibition",
        confidence=0.83,
        reasoning="Poster features illustrators",
        primary_focus="Illustration market",
    )


def test_event_type_detector_uses_cache_to_avoid_repeated_calls():
    """Detector should reuse cached result for identical poster input."""

    payload = '{"event_type": "market_fair", "confidence": 0.6}'
    fake_client = FakeClient([payload])
    detector = EventTypeDetector(fake_client)

    first = detector.detect_event_type("Art market", "Vision context")
    second = detector.detect_event_type("Art market", "Vision context")

    assert fake_client.call_count == 1
    assert first == second


def test_event_type_detector_handles_invalid_json_gracefully():
    """Invalid payloads should fall back to default result."""

    detector = EventTypeDetector(FakeClient(["not-json"]))

    result = detector.detect_event_type("Poster", "")

    assert result == EventTypeResult()


def test_dynamic_entity_limit_manager_adjusts_limits():
    """Dynamic limits adapt to poster length and candidate counts."""

    manager = DynamicEntityLimitManager()

    long_dense_limit = manager.get_dynamic_limit("market_fair", 3000, 30)
    short_sparse_limit = manager.get_dynamic_limit("food_drink", 400, 5)

    assert long_dense_limit > short_sparse_limit
    assert manager._MIN_LIMIT <= short_sparse_limit <= manager._MAX_LIMIT


def test_entity_prioritisation_orders_by_event_type_and_confidence():
    """Entities should be ordered by event-type priorities then confidence."""

    manager = DynamicEntityLimitManager()
    entities = [
        EntityData(name="Main Expo", entity_type="event", context="test", confidence=0.7),
        EntityData(name="Lead Artist", entity_type="artist", context="test", confidence=0.8),
        EntityData(name="Gallery Venue", entity_type="venue", context="test", confidence=0.6),
        EntityData(name="Curator", entity_type="organizer", context="test", confidence=0.9),
    ]

    ordered = manager.prioritise_entities(entities, "art_exhibition")
    ordered_types = [entity.entity_type for entity in ordered]

    assert ordered_types[0] == "event"
    assert ordered_types[1] == "artist"
    assert ordered_types[2] == "venue"


def test_entity_prioritisation_respects_confidence_within_same_priority():
    """Within equal priority, higher confidence should appear first."""

    manager = DynamicEntityLimitManager()
    entities = [
        EntityData(name="Vendor A", entity_type="vendor", context="test", confidence=0.4),
        EntityData(name="Vendor B", entity_type="vendor", context="test", confidence=0.9),
    ]

    ordered = manager.prioritise_entities(entities, "market_fair")
    assert ordered[0].name == "Vendor B"

