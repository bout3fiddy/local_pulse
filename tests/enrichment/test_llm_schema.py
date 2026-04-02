"""Tests for LLM schema normalization and anomaly logging."""


import logging
from typing import Any

import pytest
from _pytest.logging import LogCaptureFixture

from local_pulse.pipeline.enrichment.utils.llm_schema import (
    _clamp,
    _coerce_float,
    _coerce_optional_float,
    _ensure_bool,
    _ensure_dict,
    _ensure_list,
    _ensure_str,
    log_organizer_agent_anomalies,
    normalize_entity,
    normalize_event,
    normalize_pricing,
    normalize_organizer_agent_response,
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
PRICING_DETAILS = "Tickets at door"
NUMERIC_TITLE = 123
NUMERIC_BOOL = 1
FUTURE_DATETIME = "2999-01-01T00:00:00"
MALFORMED_EVENTS = ["bad-event"]
NON_DICT_PRICING = ["free"]
WEBSITE_VALUE = "https://example.org"
NON_STRING_VALUE = 123
STRING_BOOL_TRUE = "Yes"
STRING_BOOL_FALSE = "no"
FLOAT_STRING = "1.5"
BAD_FLOAT = "not-float"
CLAMP_OVER = 2.5
CLAMP_UNDER = -1.0
CLAMP_MAX = 1.0
CLAMP_MIN = 0.0
LIST_VALUE = "value"
DICT_VALUE = {"key": "value"}
VENUE_LOCATION = "TivoliVredenburg, Utrecht"
TITLE_WITH_VENUE_SUFFIX = "Utrecht Blues Festival at TivoliVredenburg"
TITLE_WITH_AT_IN_NAME = "Afterparty at Dawn"


def test_log_organizer_agent_anomalies_emits_warnings_for_past_dates(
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
        log_organizer_agent_anomalies(vision)

    assert "past" in caplog.text
    assert "non-numeric" in caplog.text


def test_log_organizer_agent_anomalies_handles_invalid_datetime(caplog: LogCaptureFixture) -> None:
    vision = {"events": [{"datetime": INVALID_DATETIME}]}

    with caplog.at_level(logging.WARNING):
        log_organizer_agent_anomalies(vision)

    assert "not valid ISO" in caplog.text


def test_log_organizer_agent_anomalies_ignores_invalid_events_shape(
    caplog: LogCaptureFixture,
) -> None:
    vision = {"events": "invalid"}

    with caplog.at_level(logging.WARNING):
        log_organizer_agent_anomalies(vision)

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


def test_normalize_event_strips_redundant_venue_suffix_from_title() -> None:
    event: dict[str, Any] = {
        "title": TITLE_WITH_VENUE_SUFFIX,
        "location": VENUE_LOCATION,
    }

    normalized = normalize_event(event)

    assert normalized["title"] == "Utrecht Blues Festival"
    assert normalized["location"] == VENUE_LOCATION


def test_normalize_event_keeps_title_when_at_phrase_is_not_location() -> None:
    event: dict[str, Any] = {
        "title": TITLE_WITH_AT_IN_NAME,
        "location": VENUE_LOCATION,
    }

    normalized = normalize_event(event)

    assert normalized["title"] == TITLE_WITH_AT_IN_NAME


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


def test_normalize_organizer_agent_response_handles_singular_fields() -> None:
    payload: dict[str, Any] = {
        "event": {"title": TITLE_VALUE},
        "entity": {"name": ENTITY_NAME, "confidence": TEST_SCORE_095},
        "website": {"url": WEBSITE_URL, "source": WEBSITE_SOURCE},
        "moderation": {"is_safe": "no"},
    }

    normalized = normalize_organizer_agent_response(payload)

    assert len(normalized["events"]) == 1
    assert normalized["events"][0]["title"] == TITLE_VALUE
    assert len(normalized["entities"]) == 1
    assert normalized["entities"][0]["name"] == ENTITY_NAME
    assert normalized["entities"][0]["confidence"] == TEST_SCORE_095
    assert normalized["website"]["url"] == WEBSITE_URL
    assert normalized["website"]["source"] == WEBSITE_SOURCE
    assert normalized["moderation"]["is_safe"] is False


def test_normalize_pricing_from_string_payload() -> None:
    normalized = normalize_pricing(PRICING_DETAILS)

    assert normalized["details"] == PRICING_DETAILS
    assert normalized["free"] is False
    assert normalized["min"] is None
    assert normalized["max"] is None
    assert normalized["amount"] is None
    assert normalized["currency"] == ""


def test_normalize_pricing_defaults_for_empty_payload() -> None:
    normalized = normalize_pricing(None)

    assert normalized["details"] == ""
    assert normalized["free"] is False
    assert normalized["min"] is None


def test_helper_coercions_cover_edge_cases() -> None:
    assert _ensure_str(None) == ""
    assert _ensure_str(NON_STRING_VALUE) == str(NON_STRING_VALUE)
    assert _ensure_list(None) == []
    assert _ensure_list(LIST_VALUE) == [LIST_VALUE]
    assert _ensure_dict(DICT_VALUE) == DICT_VALUE
    assert _ensure_dict(LIST_VALUE) == {}
    assert _ensure_bool(STRING_BOOL_TRUE) is True
    assert _ensure_bool(STRING_BOOL_FALSE) is False
    assert _ensure_bool(NON_STRING_VALUE) is True
    assert _coerce_float(FLOAT_STRING) == float(FLOAT_STRING)
    assert _coerce_float(BAD_FLOAT, default=TEST_SCORE_07) == TEST_SCORE_07
    assert _coerce_optional_float(BAD_FLOAT) is None
    assert _clamp(CLAMP_OVER, CLAMP_MIN, CLAMP_MAX) == CLAMP_MAX
    assert _clamp(CLAMP_UNDER, CLAMP_MIN, CLAMP_MAX) == CLAMP_MIN


def test_normalize_event_coerces_numeric_and_bool_values() -> None:
    event: dict[str, Any] = {
        "title": NUMERIC_TITLE,
        "is_recurring": NUMERIC_BOOL,
        "performers": PERFORMER_VALUE,
    }

    normalized = normalize_event(event)

    assert normalized["title"] == str(NUMERIC_TITLE)
    assert normalized["is_recurring"] is True
    assert normalized["performers"] == [PERFORMER_VALUE]


def test_normalize_entity_handles_unknown_urls_and_strings() -> None:
    entity: dict[str, Any] = {
        "name": ENTITY_NAME,
        "entity_type": ENTITY_TYPE,
        "confidence": str(TEST_SCORE_09),
        "importance_score": str(TEST_SCORE_07),
        "known_urls": "not-a-dict",
    }

    normalized = normalize_entity(entity)

    assert normalized["confidence"] == TEST_SCORE_09
    assert normalized["importance_score"] == TEST_SCORE_07
    assert normalized["known_urls"]["spotify"] == ""


def test_normalize_organizer_agent_response_filters_non_dict_events() -> None:
    payload: dict[str, Any] = {
        "events": MALFORMED_EVENTS + [{"title": TITLE_VALUE}],
        "website": {"url": WEBSITE_VALUE},
    }

    normalized = normalize_organizer_agent_response(payload)

    assert len(normalized["events"]) == 1
    assert normalized["events"][0]["title"] == TITLE_VALUE


def test_log_organizer_agent_anomalies_skips_non_dict_events(caplog: LogCaptureFixture) -> None:
    vision = {"events": MALFORMED_EVENTS}

    with caplog.at_level(logging.WARNING):
        log_organizer_agent_anomalies(vision)

    assert caplog.text == ""


def test_log_organizer_agent_anomalies_handles_future_datetime_without_warning(
    caplog: LogCaptureFixture,
) -> None:
    vision = {"events": [{"datetime": FUTURE_DATETIME, "pricing": NON_DICT_PRICING}]}

    with caplog.at_level(logging.WARNING):
        log_organizer_agent_anomalies(vision)

    assert "past" not in caplog.text
