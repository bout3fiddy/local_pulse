from __future__ import annotations

import pytest

from apps.agent.api.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_rate_limiter_blocks_and_resets(monkeypatch: pytest.MonkeyPatch) -> None:
    now = {"value": 0.0}

    def _monotonic() -> float:
        return now["value"]

    monkeypatch.setattr("apps.agent.api.rate_limiter.time.monotonic", _monotonic)

    limiter = RateLimiter(limit=2, window_seconds=10)

    assert await limiter.check("user") is None
    assert await limiter.check("user") is None

    retry_after = await limiter.check("user")
    assert retry_after is not None

    now["value"] = 11.0
    assert await limiter.check("user") is None


@pytest.mark.asyncio
async def test_rate_limiter_cleans_up_stale_buckets(monkeypatch: pytest.MonkeyPatch) -> None:
    now = {"value": 0.0}

    def _monotonic() -> float:
        return now["value"]

    monkeypatch.setattr("apps.agent.api.rate_limiter.time.monotonic", _monotonic)

    limiter = RateLimiter(limit=1, window_seconds=10)
    await limiter.check("user-a")
    assert "user-a" in limiter._buckets

    now["value"] = 20.0
    await limiter.check("user-b")

    assert "user-a" not in limiter._buckets
