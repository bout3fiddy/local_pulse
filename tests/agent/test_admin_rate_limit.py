from __future__ import annotations

import pytest
from fastapi import HTTPException

from apps.agent.api import routes
from apps.agent.api.rate_limiter import RateLimiter


@pytest.mark.asyncio
async def test_rate_limit_bypass_for_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANALYTICS_ADMIN_ALLOWLIST", raising=False)
    monkeypatch.delenv("ADMIN_ANALYTICS_ALLOWLIST", raising=False)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")

    limiter = RateLimiter(limit=1, window_seconds=60)
    is_admin = routes._is_admin_user_email("admin@example.com")

    await routes._enforce_rate_limit(limiter, key="admin@example.com", is_admin=is_admin)
    await routes._enforce_rate_limit(limiter, key="admin@example.com", is_admin=is_admin)


@pytest.mark.asyncio
async def test_rate_limit_applies_to_non_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANALYTICS_ADMIN_ALLOWLIST", raising=False)
    monkeypatch.delenv("ADMIN_ANALYTICS_ALLOWLIST", raising=False)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.com")

    limiter = RateLimiter(limit=1, window_seconds=60)
    is_admin = routes._is_admin_user_email("user@example.com")

    await routes._enforce_rate_limit(limiter, key="user@example.com", is_admin=is_admin)
    with pytest.raises(HTTPException) as exc:
        await routes._enforce_rate_limit(limiter, key="user@example.com", is_admin=is_admin)

    assert exc.value.status_code == 429


@pytest.mark.asyncio
async def test_rate_limit_bypass_for_allowlisted_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ADMIN_EMAIL", raising=False)
    monkeypatch.setenv("ANALYTICS_ADMIN_ALLOWLIST", "admin@example.com,other@example.com")
    monkeypatch.delenv("ADMIN_ANALYTICS_ALLOWLIST", raising=False)

    limiter = RateLimiter(limit=1, window_seconds=60)
    is_admin = routes._is_admin_user_email("admin@example.com")

    await routes._enforce_rate_limit(limiter, key="admin@example.com", is_admin=is_admin)
    await routes._enforce_rate_limit(limiter, key="admin@example.com", is_admin=is_admin)
