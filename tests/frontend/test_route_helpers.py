"""Tests for shared route orchestration helpers."""

import os
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from fastapi.responses import JSONResponse

os.environ.setdefault("DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")

from local_pulse.public_runtime.api._route_helpers import (
    _resolve_runtime_user_from_token,
    json_with_cache,
    require_db_pool,
    require_user_email,
    require_user_id,
    run_timed_json_route,
)
from local_pulse.shared.workos_auth import (
    WorkOSAuthInfrastructureError,
    WorkOSTokenValidationError,
)


# ---------------------------------------------------------------------------
# require_db_pool
# ---------------------------------------------------------------------------


def test_require_db_pool_raises_when_none(monkeypatch: pytest.MonkeyPatch) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    monkeypatch.setattr(_route_helpers.db, "pool", None)
    with pytest.raises(HTTPException) as exc_info:
        require_db_pool()
    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Database unavailable"


def test_require_db_pool_passes_when_available(monkeypatch: pytest.MonkeyPatch) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    monkeypatch.setattr(_route_helpers.db, "pool", MagicMock())
    require_db_pool()  # should not raise


# ---------------------------------------------------------------------------
# require_user_email / require_user_id
# ---------------------------------------------------------------------------


def test_require_user_email_returns_email() -> None:
    assert require_user_email({"email": "a@b.com"}) == "a@b.com"


def test_require_user_email_raises_when_missing() -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_user_email({})
    assert exc_info.value.status_code == 401


def test_require_user_id_returns_id() -> None:
    assert require_user_id({"id": "user-1"}) == "user-1"


def test_require_user_id_raises_when_missing() -> None:
    with pytest.raises(HTTPException) as exc_info:
        require_user_id({})
    assert exc_info.value.status_code == 401


# ---------------------------------------------------------------------------
# json_with_cache
# ---------------------------------------------------------------------------


def test_json_with_cache_sets_header() -> None:
    response = json_with_cache({"ok": True}, cache_control="public, max-age=60")
    assert response.headers["Cache-Control"] == "public, max-age=60"
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# run_timed_json_route
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_run_timed_json_route_returns_response() -> None:
    expected = JSONResponse(content={"data": 1})
    result = await run_timed_json_route(
        fetch_data=AsyncMock(return_value=42),
        to_response=lambda _: expected,
        db_timing_label="test.db",
        total_timing_label="test.total",
        error_log_message="test error",
        error_detail="fail",
    )
    assert result is expected


@pytest.mark.asyncio
async def test_run_timed_json_route_raises_http_exception() -> None:
    async def _fail() -> None:
        raise HTTPException(status_code=404, detail="Not found")

    with pytest.raises(HTTPException) as exc_info:
        await run_timed_json_route(
            fetch_data=_fail,
            to_response=lambda _: JSONResponse(content={}),
            db_timing_label="test.db",
            total_timing_label="test.total",
            error_log_message="test error",
            error_detail="fail",
        )
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_run_timed_json_route_wraps_unexpected_errors() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await run_timed_json_route(
            fetch_data=AsyncMock(side_effect=RuntimeError("boom")),
            to_response=lambda _: JSONResponse(content={}),
            db_timing_label="test.db",
            total_timing_label="test.total",
            error_log_message="test error",
            error_detail="Something failed",
        )
    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Something failed"


@pytest.mark.asyncio
async def test_resolve_runtime_user_from_token_returns_resolved_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    resolve_user = AsyncMock(return_value={"id": "user-123", "email": "test@example.com"})
    monkeypatch.setattr(_route_helpers, "resolve_user_from_access_token", resolve_user)

    result = await _resolve_runtime_user_from_token("token-123")

    assert result == {"id": "user-123", "email": "test@example.com"}


@pytest.mark.asyncio
async def test_resolve_runtime_user_from_token_raises_500_for_auth_db_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    monkeypatch.setattr(
        _route_helpers,
        "resolve_user_from_access_token",
        AsyncMock(side_effect=RuntimeError("auth db unavailable")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await _resolve_runtime_user_from_token("token-123")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Database unavailable"


@pytest.mark.asyncio
async def test_resolve_runtime_user_from_token_raises_500_for_workos_infra_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    monkeypatch.setattr(
        _route_helpers,
        "resolve_user_from_access_token",
        AsyncMock(side_effect=WorkOSAuthInfrastructureError("jwks timeout")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await _resolve_runtime_user_from_token("token-123")

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Authentication unavailable"


@pytest.mark.asyncio
async def test_resolve_runtime_user_from_token_keeps_invalid_tokens_as_401(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.api import _route_helpers

    monkeypatch.setattr(
        _route_helpers,
        "resolve_user_from_access_token",
        AsyncMock(side_effect=WorkOSTokenValidationError("Invalid iss claim")),
    )

    with pytest.raises(HTTPException) as exc_info:
        await _resolve_runtime_user_from_token("token-123")

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Authentication failed"
