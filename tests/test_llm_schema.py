"""Tests for LLM schema normalization and anomaly logging."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from _pytest.logging import LogCaptureFixture

from apps.enrichment.utils.llm_schema import (
    log_vision_anomalies,
    normalize_entity,
    normalize_event,
    normalize_pricing,
    normalize_vision_response,
)
from tests.constants import (
    TEST_SCORE_07,
    TEST_SCORE_09,
    TEST_SCORE_095,
    TEST_SCORE_HIGH,
)

PAST_DATETIME = "2000-01-01T00:00:00+00:00"
INVALID_DATETIME = "not-a-date"
TITLE_VALUE = "Event"
DESCRIPTION_VALUE = "Description"
DATE_VALUE = "2025-01-01"
PERFORMER_VALUE = "DJ"
ENTITY_NAME = "Artist"
ENTITY_TYPE = "performer"
WEBSITE_URL = "https://example.com"
WEBSITE_SOURCE = "manual"
CURRENCY_VALUE = "USD"
DETAILS_VALUE = "advance tickets"
NON_NUMERIC_VALUE = "ten"


def test_log_vision_anomalies_emits_warnings_for_past_dates(
    caplog: LogCaptureFixture,
) -> None:
    vision = {
        "events": [
            {
                "datetime": PAST_DATETIME,
                "pricing": {"amount": NON_NUMERIC_VALUE},
            }
        ]
    }

    with caplog.at_level(logging.WARNING):
        log_vision_anomalies(vision)

    assert "past" in caplog.text
    assert "non-numeric" in caplog.text


def test_log_vision_anomalies_handles_invalid_datetime(caplog: LogCaptureFixture) -> None:
    vision = {"events": [{"datetime": INVALID_DATETIME}]}

    with caplog.at_level(logging.WARNING):
        log_vision_anomalies(vision)

    assert "not valid ISO" in caplog.text


def test_log_vision_anomalies_ignores_invalid_events_shape(
    caplog: LogCaptureFixture,
) -> None:
    vision = {"events": "invalid"}

    with caplog.at_level(logging.WARNING):
        log_vision_anomalies(vision)

    assert caplog.text == ""


def test_normalize_pricing_handles_dict() -> None:
    pricing: dict[str, Any] = {
        "free": "yes",
        "min": TEST_SCORE_07,
        "max": TEST_SCORE_HIGH,
        "amount": "",
        "currency": CURRENCY_VALUE,
        "details": DETAILS_VALUE,
    }

    normalized = normalize_pricing(pricing)

    assert normalized["free"] is True
    assert normalized["min"] == float(TEST_SCORE_07)
    assert normalized["max"] == float(TEST_SCORE_HIGH)
    assert normalized["amount"] is None
    assert normalized["currency"] == CURRENCY_VALUE
    assert normalized["details"] == DETAILS_VALUE


def test_normalize_event_coerces_fields() -> None:
    event: dict[str, Any] = {
        "title": TITLE_VALUE,
        "description": DESCRIPTION_VALUE,
        "date": DATE_VALUE,
        "performers": PERFORMER_VALUE,
        "is_recurring": "true",
        "pricing": {"free": False, "min": NON_NUMERIC_VALUE},
    }

    normalized = normalize_event(event)

    assert normalized["title"] == TITLE_VALUE
    assert normalized["description"] == DESCRIPTION_VALUE
    assert normalized["datetime"] == DATE_VALUE
    assert normalized["performers"] == [PERFORMER_VALUE]
    assert normalized["is_recurring"] is True
    assert normalized["pricing"]["min"] is None


def test_normalize_entity_clamps_scores() -> None:
    entity: dict[str, Any] = {
        "name": ENTITY_NAME,
        "entity_type": ENTITY_TYPE,
        "confidence": TEST_SCORE_HIGH,
        "importance_score": -1,
        "known_urls": {"website": WEBSITE_URL},
    }

    normalized = normalize_entity(entity)

    assert normalized["confidence"] == 1.0
    assert normalized["importance_score"] == 0.0
    assert normalized["known_urls"]["website"] == WEBSITE_URL


def test_normalize_vision_response_handles_singular_fields() -> None:
    payload: dict[str, Any] = {
        "event": {"title": TITLE_VALUE},
        "entity": {"name": ENTITY_NAME, "confidence": TEST_SCORE_095},
        "website": {"url": WEBSITE_URL, "source": WEBSITE_SOURCE},
        "moderation": {"is_safe": "no"},
    }

    normalized = normalize_vision_response(payload)

    assert len(normalized["events"]) == 1
    assert normalized["events"][0]["title"] == TITLE_VALUE
    assert len(normalized["entities"]) == 1
    assert normalized["entities"][0]["name"] == ENTITY_NAME
    assert normalized["entities"][0]["confidence"] == TEST_SCORE_095
    assert normalized["website"]["url"] == WEBSITE_URL
    assert normalized["website"]["source"] == WEBSITE_SOURCE
    assert normalized["moderation"]["is_safe"] is False
