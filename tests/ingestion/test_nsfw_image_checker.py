"""Unit tests for the publish-time NSFW image checker."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock

import pytest

from local_pulse.ingestion.core.nsfw_image_checker import (
    NsfwImageChecker,
    _SimpleLRU,
)
from local_pulse.integrations.openrouter.models import OpenRouterAPIError


@pytest.mark.asyncio
async def test_check_returns_safe_when_image_passes() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = AsyncMock(return_value='{"is_safe": true}')
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache)
    verdict = await checker.check(b"fake image bytes")
    assert verdict.is_safe is True


@pytest.mark.asyncio
async def test_check_returns_unsafe_when_image_fails() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = AsyncMock(
        return_value='{"is_safe": false, "reason": "explicit_content", "details": "nudity"}'
    )
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache)
    verdict = await checker.check(b"fake nsfw bytes")
    assert verdict.is_safe is False
    assert verdict.reason == "explicit_content"


@pytest.mark.asyncio
async def test_check_caches_by_sha256() -> None:
    call_count = 0

    async def stub(*_args: Any, **_kwargs: Any) -> str:
        nonlocal call_count
        call_count += 1
        return '{"is_safe": true}'

    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = stub
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache)

    payload = b"identical bytes"
    await checker.check(payload)
    await checker.check(payload)
    await checker.check(payload)

    assert call_count == 1


@pytest.mark.asyncio
async def test_check_fails_closed_on_timeout() -> None:
    async def slow(*_args: Any, **_kwargs: Any) -> str:
        await asyncio.sleep(2)
        return '{"is_safe": true}'

    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = slow
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache, timeout_seconds=0.05)
    verdict = await checker.check(b"some bytes")
    assert verdict.is_safe is False
    assert verdict.reason == "nsfw_timeout"


@pytest.mark.asyncio
async def test_check_fails_closed_on_api_error() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = AsyncMock(side_effect=OpenRouterAPIError("nope"))
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache)
    verdict = await checker.check(b"some bytes")
    assert verdict.is_safe is False
    assert verdict.reason == "nsfw_error"


@pytest.mark.asyncio
async def test_check_handles_empty_bytes_as_safe() -> None:
    fake_client: Any = type("Fake", (), {})()
    fake_client.generate_multimodal_async = AsyncMock(return_value='{"is_safe": true}')
    cache = _SimpleLRU(8)
    checker = NsfwImageChecker(client=fake_client, cache=cache)
    verdict = await checker.check(b"")
    # Empty image short-circuits to safe; the publish path validates media
    # presence separately so we never accept empty bytes silently.
    assert verdict.is_safe is True
    fake_client.generate_multimodal_async.assert_not_called()


def test_lru_evicts_oldest() -> None:
    from local_pulse.ingestion.core.safety_moderator import SafetyVerdict

    cache = _SimpleLRU(2)
    cache.put("a", SafetyVerdict.safe())
    cache.put("b", SafetyVerdict.safe())
    cache.put("c", SafetyVerdict.safe())  # evicts "a"
    assert cache.get("a") is None
    assert cache.get("b") is not None
    assert cache.get("c") is not None
