"""Tests for MCP token route auth-user resolution."""

from __future__ import annotations

import importlib
import sys
from uuid import UUID

import pytest
from fastapi import HTTPException


class _FakeConn:
    def __init__(self, *, responses: list[object | None]) -> None:
        self._responses = responses
        self.calls: list[tuple[str, object]] = []

    async def fetchval(self, query: str, value: object) -> object | None:
        self.calls.append((" ".join(query.split()), value))
        if not self._responses:
            return None
        return self._responses.pop(0)


def _import_mcp_token_routes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    if "apps.frontend.api.mcp_token_routes" in sys.modules:
        monkeypatch.delitem(sys.modules, "apps.frontend.api.mcp_token_routes")
    return importlib.import_module("apps.frontend.api.mcp_token_routes")


@pytest.mark.asyncio
async def test_resolve_auth_user_id_uses_claim_user_id_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp_token_routes = _import_mcp_token_routes(monkeypatch)
    expected = UUID("11111111-1111-1111-1111-111111111111")
    conn = _FakeConn(responses=[expected])

    user_id = await mcp_token_routes._resolve_auth_user_id_for_mcp(
        conn,
        user={"id": str(expected), "email": "dev@example.com"},
    )

    assert user_id == expected
    assert len(conn.calls) == 1
    assert "FROM auth.users" in conn.calls[0][0]


@pytest.mark.asyncio
async def test_resolve_auth_user_id_falls_back_to_bypass_email_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp_token_routes = _import_mcp_token_routes(monkeypatch)
    claimed = UUID("00000000-0000-0000-0000-000000000000")
    resolved = UUID("22222222-2222-2222-2222-222222222222")
    conn = _FakeConn(responses=[None, resolved])

    user_id = await mcp_token_routes._resolve_auth_user_id_for_mcp(
        conn,
        user={
            "id": str(claimed),
            "email": "BypassUser@example.com",
            "user_metadata": {"auth_bypass": True},
        },
    )

    assert user_id == resolved
    assert len(conn.calls) == 2
    assert "WHERE lower(email) = lower($1)" in conn.calls[1][0]
    assert conn.calls[1][1] == "BypassUser@example.com"


@pytest.mark.asyncio
async def test_resolve_auth_user_id_rejects_missing_bypass_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp_token_routes = _import_mcp_token_routes(monkeypatch)
    conn = _FakeConn(responses=[None, None])

    with pytest.raises(HTTPException) as exc_info:
        await mcp_token_routes._resolve_auth_user_id_for_mcp(
            conn,
            user={
                "id": "00000000-0000-0000-0000-000000000000",
                "email": "missing@example.com",
                "user_metadata": {"auth_bypass": True},
            },
        )

    assert exc_info.value.status_code == 401
    assert "Auth bypass user is not present in auth.users" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_lock_mcp_token_quota_row_uses_for_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mcp_token_routes = _import_mcp_token_routes(monkeypatch)
    user_id = UUID("33333333-3333-3333-3333-333333333333")
    conn = _FakeConn(responses=[user_id])

    await mcp_token_routes._lock_mcp_token_quota_row(conn, user_id=user_id)

    assert len(conn.calls) == 1
    query, value = conn.calls[0]
    assert "FOR UPDATE" in query
    assert value == user_id
