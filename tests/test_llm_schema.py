"""Tests for LLM schema normalization and anomaly logging."""

import logging

from apps.enrichment.utils.llm_schema import log_vision_anomalies


def test_log_vision_anomalies_emits_warnings_for_past_dates(caplog) -> None:
    vision = {
        "events": [
            {
                "datetime": "2000-01-01T00:00:00+00:00",
                "pricing": {"amount": "10"},
            }
        ]
    }

    with caplog.at_level(logging.WARNING):
        log_vision_anomalies(vision)

    assert "past" in caplog.text
    assert "non-numeric" in caplog.text


def test_log_vision_anomalies_handles_invalid_datetime(caplog) -> None:
    vision = {"events": [{"datetime": "not-a-date"}]}

    with caplog.at_level(logging.WARNING):
        log_vision_anomalies(vision)

    assert "not valid ISO" in caplog.text
