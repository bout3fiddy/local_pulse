"""Tests for enrichment metrics helpers."""

from local_pulse.pipeline.enrichment.utils.metrics import get_metrics_snapshot, increment_metric


def test_increment_metric_updates_known_keys() -> None:
    before = get_metrics_snapshot()
    increment_metric("invalid_json")
    after = get_metrics_snapshot()

    assert after["invalid_json"] == before["invalid_json"] + 1


def test_increment_metric_ignores_unknown_keys() -> None:
    before = get_metrics_snapshot()
    increment_metric("unknown_metric")
    after = get_metrics_snapshot()

    assert after == before


def test_increment_metric_ignores_non_positive() -> None:
    before = get_metrics_snapshot()
    increment_metric("compile_failures", value=0)
    increment_metric("compile_failures", value=-2)
    after = get_metrics_snapshot()

    assert after == before
