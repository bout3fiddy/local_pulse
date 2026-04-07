"""Unit tests for the publish-time text safety moderator."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock

import pytest

from local_pulse.ingestion.core.event_draft_data import (
    DateRange,
    EventDraftData,
)
from local_pulse.ingestion.core.safety_moderator import (
    SafetyModerator,
    SafetyVerdict,
    _parse_verdict_json,
)
from local_pulse.integrations.openrouter.models import OpenRouterAPIError


def _draft() -> EventDraftData:
    from datetime import datetime, timezone

    return EventDraftData(
        title="Omar Souleyman",
        venue_name="Melkweg",
        event_datetime_ranges=[
            DateRange(start=datetime(2026, 5, 21, 20, 0, tzinfo=timezone.utc))
        ],
        description="High-energy show",
    )


def test_parse_verdict_safe() -> None:
    verdict = _parse_verdict_json('{"is_safe": true, "reason": "", "details": ""}')
    assert verdict.is_safe is True
    assert verdict.reason is None


def test_parse_verdict_unsafe() -> None:
    verdict = _parse_verdict_json(
        '{"is_safe": false, "reason": "violence", "details": "Calls for harm"}'
    )
    assert verdict.is_safe is False
    assert verdict.reason == "violence"
    assert verdict.details == "Calls for harm"


def test_parse_verdict_strips_code_fence() -> None:
    raw = "```json\n{\"is_safe\": true}\n```"
    verdict = _parse_verdict_json(raw)
    assert verdict.is_safe is True


def test_parse_verdict_invalid_json_fails_closed() -> None:
    verdict = _parse_verdict_json("not json at all")
    assert verdict.is_safe is False
    assert verdict.reason == "moderator_invalid_json"


def test_parse_verdict_missing_is_safe_fails_closed() -> None:
    verdict = _parse_verdict_json('{"reason": "x"}')
    assert verdict.is_safe is False
    assert verdict.reason == "moderator_invalid_shape"


@pytest.mark.asyncio
async def test_check_text_returns_safe_when_llm_says_safe() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_text_async = AsyncMock(return_value='{"is_safe": true}')
    moderator = SafetyModerator(client=fake_client)
    verdict = await moderator.check_text(_draft())
    assert verdict.is_safe is True


@pytest.mark.asyncio
async def test_check_text_returns_unsafe_when_llm_says_unsafe() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_text_async = AsyncMock(
        return_value='{"is_safe": false, "reason": "hate_speech", "details": "Slurs"}'
    )
    moderator = SafetyModerator(client=fake_client)
    verdict = await moderator.check_text(_draft())
    assert verdict.is_safe is False
    assert verdict.reason == "hate_speech"


@pytest.mark.asyncio
async def test_check_text_fails_closed_on_timeout() -> None:
    async def slow(*_args: Any, **_kwargs: Any) -> str:
        await asyncio.sleep(2)
        return '{"is_safe": true}'

    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_text_async = slow
    moderator = SafetyModerator(client=fake_client, timeout_seconds=0.05)
    verdict = await moderator.check_text(_draft())
    assert verdict.is_safe is False
    assert verdict.reason == "moderator_timeout"


@pytest.mark.asyncio
async def test_check_text_fails_closed_on_api_error() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_text_async = AsyncMock(side_effect=OpenRouterAPIError("nope"))
    moderator = SafetyModerator(client=fake_client)
    verdict = await moderator.check_text(_draft())
    assert verdict.is_safe is False
    assert verdict.reason == "moderator_error"


@pytest.mark.asyncio
async def test_safety_verdict_helpers() -> None:
    safe = SafetyVerdict.safe()
    unsafe = SafetyVerdict.unsafe("violence", "details")
    assert safe.is_safe is True and safe.reason is None
    assert unsafe.is_safe is False and unsafe.reason == "violence"
