"""Tests for CLI token route auth-user resolution and handlers."""

import importlib
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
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


class _Acquire:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    async def __aenter__(self) -> object:
        return self._conn

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Transaction:
    async def __aenter__(self) -> "_Transaction":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> bool:
        return False


class _Pool:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    def acquire(self) -> _Acquire:
        return _Acquire(self._conn)


class _RouteConn:
    def __init__(
        self,
        *,
        fetch_rows: list[object] | None = None,
        fetchval_values: list[object | None] | None = None,
        fetchrow_values: list[object | None] | None = None,
    ) -> None:
        self.fetch_rows = fetch_rows or []
        self.fetchval_values = fetchval_values or []
        self.fetchrow_values = fetchrow_values or []

    def transaction(self) -> _Transaction:
        return _Transaction()

    async def fetch(self, _query: str, *_args: object) -> list[object]:
        return self.fetch_rows

    async def fetchval(self, _query: str, *_args: object) -> object | None:
        if not self.fetchval_values:
            return None
        return self.fetchval_values.pop(0)

    async def fetchrow(self, _query: str, *_args: object) -> object | None:
        if not self.fetchrow_values:
            return None
        return self.fetchrow_values.pop(0)


def _import_cli_token_routes(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    if "local_pulse.public_runtime.api.cli_token_routes" in sys.modules:
        monkeypatch.delitem(sys.modules, "local_pulse.public_runtime.api.cli_token_routes")
    return importlib.import_module("local_pulse.public_runtime.api.cli_token_routes")


@pytest.mark.asyncio
async def test_resolve_auth_user_id_uses_claim_user_id_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    expected = UUID("11111111-1111-1111-1111-111111111111")
    conn = _FakeConn(responses=[expected])

    user_id = await cli_token_routes._resolve_auth_user_id_for_cli(
        conn,
        user={"id": str(expected), "email": "dev@example.com"},
    )

    assert user_id == expected
    assert len(conn.calls) == 1
    assert "FROM user_profiles" in conn.calls[0][0]


@pytest.mark.asyncio
async def test_resolve_auth_user_id_falls_back_to_identity_map(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """WorkOS users without a user_profiles row but with an identity_map entry should resolve."""
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    claimed = UUID("00000000-0000-0000-0000-000000000000")
    # user_profiles returns None, identity_map returns the UUID
    conn = _FakeConn(responses=[None, claimed])

    user_id = await cli_token_routes._resolve_auth_user_id_for_cli(
        conn,
        user={"id": str(claimed), "email": "new-workos-user@example.com"},
    )

    assert user_id == claimed
    assert len(conn.calls) == 2
    assert "FROM user_profiles" in conn.calls[0][0]
    assert "FROM user_identity_map" in conn.calls[1][0]


@pytest.mark.asyncio
async def test_resolve_auth_user_id_falls_back_to_profile_email_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    claimed = UUID("00000000-0000-0000-0000-000000000000")
    resolved = UUID("22222222-2222-2222-2222-222222222222")
    # user_profiles(id) None, identity_map(id) None, user_profiles(email) resolved
    conn = _FakeConn(responses=[None, None, resolved])

    user_id = await cli_token_routes._resolve_auth_user_id_for_cli(
        conn,
        user={
            "id": str(claimed),
            "email": "BypassUser@example.com",
            "user_metadata": {"auth_bypass": True},
        },
    )

    assert user_id == resolved
    assert len(conn.calls) == 3
    assert "FROM user_profiles" in conn.calls[2][0]
    assert "WHERE lower(email) = lower($1)" in conn.calls[2][0]
    assert conn.calls[2][1] == "BypassUser@example.com"


@pytest.mark.asyncio
async def test_resolve_auth_user_id_falls_back_to_identity_map_email_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Auth-bypass users without a user_profiles row resolve via identity_map email."""
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    claimed = UUID("00000000-0000-0000-0000-000000000000")
    resolved = UUID("33333333-3333-3333-3333-333333333333")
    # user_profiles(id) None, identity_map(id) None, user_profiles(email) None,
    # identity_map(email) resolved
    conn = _FakeConn(responses=[None, None, None, resolved])

    user_id = await cli_token_routes._resolve_auth_user_id_for_cli(
        conn,
        user={
            "id": str(claimed),
            "email": "bypass@example.com",
        },
    )

    assert user_id == resolved
    assert len(conn.calls) == 4
    assert "FROM user_identity_map" in conn.calls[3][0]
    assert "WHERE lower(email) = lower($1)" in conn.calls[3][0]


@pytest.mark.asyncio
async def test_resolve_auth_user_id_rejects_missing_bypass_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    # user_profiles(id) None, identity_map(id) None,
    # user_profiles(email) None, identity_map(email) None
    conn = _FakeConn(responses=[None, None, None, None])

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes._resolve_auth_user_id_for_cli(
            conn,
            user={
                "id": "00000000-0000-0000-0000-000000000000",
                "email": "missing@example.com",
                "user_metadata": {"auth_bypass": True},
            },
        )

    assert exc_info.value.status_code == 401
    assert "User not found" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_lock_cli_token_quota_row_uses_64_bit_advisory_lock_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("33333333-3333-3333-3333-333333333333")
    conn = _FakeConn(responses=[user_id])

    await cli_token_routes._lock_cli_token_quota_row(conn, user_id=user_id)

    assert len(conn.calls) == 1
    query, value = conn.calls[0]
    assert "pg_advisory_xact_lock" in query
    assert "md5" in query
    assert "bit(64)" in query
    assert value == user_id


def test_serialize_cli_token_row_serializes_datetime_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    created_at = datetime(2026, 2, 24, 12, 0, tzinfo=timezone.utc)
    expires_at = datetime(2026, 3, 24, 12, 0, tzinfo=timezone.utc)
    row = {
        "id": UUID("44444444-4444-4444-4444-444444444444"),
        "name": "Primary CLI Token",
        "scopes": ["write"],
        "token_prefix": "lp_cli_44444444-4444-4444-4444-444444444444",
        "expires_at": expires_at,
        "created_at": created_at,
        "last_used_at": None,
    }

    serialized = cli_token_routes._serialize_cli_token_row(row)

    assert serialized["id"] == "44444444-4444-4444-4444-444444444444"
    assert serialized["scopes"] == ["write"]
    assert serialized["expires_at"] == expires_at.isoformat()
    assert serialized["created_at"] == created_at.isoformat()
    assert serialized["last_used_at"] is None


def test_serialize_created_cli_token_response_maps_token_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    created_at = datetime(2026, 2, 24, 12, 0, tzinfo=timezone.utc)
    row = {
        "id": UUID("55555555-5555-5555-5555-555555555555"),
        "name": "Secondary CLI Token",
        "scopes": None,
        "token_prefix": "lp_cli_55555555-5555-5555-5555-555555555555",
        "expires_at": None,
        "created_at": created_at,
        "last_used_at": None,
    }

    payload = cli_token_routes._serialize_created_cli_token_response(
        row=row,
        plaintext_token="lp_test_token",
    )

    assert payload["token"] == "lp_test_token"
    assert payload["token_id"] == "55555555-5555-5555-5555-555555555555"
    assert payload["name"] == "Secondary CLI Token"
    assert payload["scopes"] == []
    assert payload["created_at"] == created_at.isoformat()


def test_require_user_id_rejects_missing_and_invalid_claims(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)

    with pytest.raises(HTTPException) as missing:
        cli_token_routes._require_user_id({"email": "dev@example.com"})
    assert missing.value.status_code == 401
    assert "missing user id claim" in missing.value.detail

    with pytest.raises(HTTPException) as invalid:
        cli_token_routes._require_user_id({"id": "not-a-uuid"})
    assert invalid.value.status_code == 401
    assert "invalid user id" in invalid.value.detail


@pytest.mark.asyncio
async def test_list_cli_tokens_requires_database_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    monkeypatch.setattr(cli_token_routes.db, "pool", None)

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes.list_cli_tokens(user={"id": "00000000-0000-0000-0000-000000000001"})

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Database unavailable"


@pytest.mark.asyncio
async def test_list_cli_tokens_returns_serialized_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    created_at = datetime(2026, 2, 24, 12, 0, tzinfo=timezone.utc)
    expires_at = datetime(2026, 3, 24, 12, 0, tzinfo=timezone.utc)
    row = {
        "id": UUID("66666666-6666-6666-6666-666666666666"),
        "name": "Token A",
        "scopes": None,
        "token_prefix": "lp_cli_66666666-6666-6666-6666-666666666666",
        "expires_at": expires_at,
        "created_at": created_at,
        "last_used_at": None,
    }
    conn = _RouteConn(fetch_rows=[row])

    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(conn))
    monkeypatch.setattr(
        cli_token_routes,
        "_resolve_auth_user_id_for_cli",
        AsyncMock(return_value=UUID("00000000-0000-0000-0000-000000000001")),
    )

    payload = await cli_token_routes.list_cli_tokens(
        user={"id": "00000000-0000-0000-0000-000000000001"}
    )

    assert payload["tokens"][0]["id"] == "66666666-6666-6666-6666-666666666666"


@pytest.mark.asyncio
async def test_create_cli_token_returns_created_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("77777777-7777-7777-7777-777777777777")
    token_id = UUID("88888888-8888-8888-8888-888888888888")
    conn = _RouteConn(
        fetchval_values=[1],
        fetchrow_values=[
            {
                "id": token_id,
                "name": "Primary",
                "scopes": ["write"],
                "token_prefix": f"lp_cli_{token_id}",
                "expires_at": datetime(2026, 3, 24, 12, 0, tzinfo=timezone.utc),
                "created_at": datetime(2026, 2, 24, 12, 0, tzinfo=timezone.utc),
            }
        ],
    )

    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(conn))
    monkeypatch.setattr(cli_token_routes, "uuid4", lambda: token_id)
    monkeypatch.setattr(cli_token_routes, "generate_token_secret", lambda: "secret")
    monkeypatch.setattr(cli_token_routes, "hash_token_secret", lambda _secret: "hash")
    monkeypatch.setattr(
        cli_token_routes,
        "get_cli_token_settings",
        lambda: SimpleNamespace(
            max_active_tokens_per_user=5, token_ttl_days=30, write_scope="write"
        ),
    )
    monkeypatch.setattr(cli_token_routes, "_resolve_auth_user_id_for_cli", AsyncMock(return_value=user_id))
    monkeypatch.setattr(cli_token_routes, "_lock_cli_token_quota_row", AsyncMock(return_value=None))

    payload = await cli_token_routes.create_cli_token(
        cli_token_routes.CreateCliTokenRequest(name="Primary"),
        user={"id": str(user_id)},
    )

    assert payload["token"] == f"lp_cli_{token_id}_secret"
    assert payload["token_id"] == str(token_id)
    assert payload["name"] == "Primary"


@pytest.mark.asyncio
async def test_create_cli_token_rejects_quota_exhaustion(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("77777777-7777-7777-7777-777777777777")
    conn = _RouteConn(fetchval_values=[5])

    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(conn))
    monkeypatch.setattr(
        cli_token_routes,
        "get_cli_token_settings",
        lambda: SimpleNamespace(
            max_active_tokens_per_user=5, token_ttl_days=30, write_scope="write"
        ),
    )
    monkeypatch.setattr(cli_token_routes, "_resolve_auth_user_id_for_cli", AsyncMock(return_value=user_id))
    monkeypatch.setattr(cli_token_routes, "_lock_cli_token_quota_row", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes.create_cli_token(
            cli_token_routes.CreateCliTokenRequest(name="Primary"),
            user={"id": str(user_id)},
        )

    assert exc_info.value.status_code == 409
    assert exc_info.value.detail == "Maximum active CLI tokens reached for this user"


@pytest.mark.asyncio
async def test_create_cli_token_raises_when_insert_returns_no_row(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("77777777-7777-7777-7777-777777777777")
    token_id = UUID("88888888-8888-8888-8888-888888888888")
    conn = _RouteConn(fetchval_values=[1], fetchrow_values=[None])

    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(conn))
    monkeypatch.setattr(cli_token_routes, "uuid4", lambda: token_id)
    monkeypatch.setattr(cli_token_routes, "generate_token_secret", lambda: "secret")
    monkeypatch.setattr(cli_token_routes, "hash_token_secret", lambda _secret: "hash")
    monkeypatch.setattr(
        cli_token_routes,
        "get_cli_token_settings",
        lambda: SimpleNamespace(
            max_active_tokens_per_user=5, token_ttl_days=30, write_scope="write"
        ),
    )
    monkeypatch.setattr(cli_token_routes, "_resolve_auth_user_id_for_cli", AsyncMock(return_value=user_id))
    monkeypatch.setattr(cli_token_routes, "_lock_cli_token_quota_row", AsyncMock(return_value=None))

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes.create_cli_token(
            cli_token_routes.CreateCliTokenRequest(name="Primary"),
            user={"id": str(user_id)},
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to create CLI token"


@pytest.mark.asyncio
async def test_revoke_cli_token_returns_revoked_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("99999999-9999-9999-9999-999999999999")
    revoked_id = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")

    monkeypatch.setattr(cli_token_routes, "_resolve_auth_user_id_for_cli", AsyncMock(return_value=user_id))
    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(_RouteConn(fetchval_values=[revoked_id])))

    payload = await cli_token_routes.revoke_cli_token(str(revoked_id), user={"id": str(user_id)})

    assert payload == {"revoked": True, "token_id": str(revoked_id)}


@pytest.mark.asyncio
async def test_revoke_cli_token_returns_not_found_for_invalid_uuid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(_RouteConn()))

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes.revoke_cli_token(
            token_id="not-a-uuid",
            user={"id": "00000000-0000-0000-0000-000000000001"},
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "CLI token not found"


@pytest.mark.asyncio
async def test_revoke_cli_token_returns_not_found_for_missing_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli_token_routes = _import_cli_token_routes(monkeypatch)
    user_id = UUID("99999999-9999-9999-9999-999999999999")
    token_id = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    conn = _RouteConn(fetchval_values=[None])

    monkeypatch.setattr(cli_token_routes, "_resolve_auth_user_id_for_cli", AsyncMock(return_value=user_id))
    monkeypatch.setattr(cli_token_routes.db, "pool", _Pool(conn))

    with pytest.raises(HTTPException) as exc_info:
        await cli_token_routes.revoke_cli_token(str(token_id), user={"id": str(user_id)})

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "CLI token not found"
