"""Tests for shared route prefix normalization."""

from local_pulse.shared.route_prefix import normalize_route_prefix


def test_normalize_route_prefix_handles_empty_values() -> None:
    assert normalize_route_prefix("") is None
    assert normalize_route_prefix("   ") is None
    assert normalize_route_prefix("/") is None


def test_normalize_route_prefix_normalizes_non_empty_values() -> None:
    assert normalize_route_prefix("ingestion") == "/ingestion"
    assert normalize_route_prefix(" /ingestion ") == "/ingestion"
    assert normalize_route_prefix("/ingestion/") == "/ingestion"
