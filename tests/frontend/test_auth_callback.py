"""Tests for WorkOS OAuth callback, logout, and refresh endpoints."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from local_pulse.public_runtime.api import auth_routes
from local_pulse.shared.auth_config import AuthConfigValues
from local_pulse.shared.workos_auth import WorkOSTokenValidationError

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _reset_workos_client():
    """Reset the cached WorkOS client between tests."""
    auth_routes._workos_client = None
    yield
    auth_routes._workos_client = None


def _mock_workos_client(*, sealed_session="sealed-session-data"):
    """Create a mock WorkOS client."""
    mock_auth_response = SimpleNamespace(sealed_session=sealed_session)
    mock_client = MagicMock()
    mock_client.user_management.authenticate_with_code.return_value = mock_auth_response
    return mock_client


# ---------------------------------------------------------------------------
# auth_callback tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auth_callback_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful code exchange sets cookie and redirects to /."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(code="test-code", state=None)

    assert response.status_code == 302
    assert response.headers["location"] == "/"
    # Check cookie is set
    cookie_header = response.headers.get("set-cookie", "")
    assert "wos-session=sealed-session-data" in cookie_header


@pytest.mark.asyncio
async def test_auth_callback_preserves_state_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    """State parameter is used as redirect URL."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(
        code="test-code",
        state="/events/amsterdam/e/show--poster-1",
    )

    assert response.status_code == 302
    assert response.headers["location"] == "/events/amsterdam/e/show--poster-1"


@pytest.mark.asyncio
async def test_auth_callback_preserves_trailing_slash_legal_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trailing-slash legal routes remain routable after callback sanitization."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(code="test-code", state="/privacy/?from=header")

    assert response.status_code == 302
    assert response.headers["location"] == "/privacy/?from=header"


@pytest.mark.asyncio
async def test_auth_callback_rejects_non_routable_internal_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Internal paths outside the public app router fall back to /."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(code="test-code", state="/api/drafts")

    assert response.headers["location"] == "/"


@pytest.mark.asyncio
async def test_auth_callback_rejects_open_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    """External URLs in state are rejected (open redirect protection)."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(code="test-code", state="https://evil.com")

    assert response.headers["location"] == "/"


@pytest.mark.asyncio
async def test_auth_callback_rejects_protocol_relative_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Protocol-relative URLs in state are rejected."""
    mock_client = _mock_workos_client()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password-32chars-minimum!!")

    response = await auth_routes.auth_callback(code="test-code", state="//evil.com")

    assert response.headers["location"] == "/"


@pytest.mark.asyncio
async def test_auth_callback_error_redirects_to_error_page(monkeypatch: pytest.MonkeyPatch) -> None:
    """Failed code exchange redirects to error page."""
    mock_client = MagicMock()
    mock_client.user_management.authenticate_with_code.side_effect = Exception("invalid code")
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)

    response = await auth_routes.auth_callback(code="bad-code", state=None)

    assert response.status_code == 302
    assert response.headers["location"] == "/?auth_error=1"


# ---------------------------------------------------------------------------
# auth_logout tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auth_logout_clears_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    """Logout clears the session cookie."""
    mock_client = MagicMock()
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", None)

    mock_request = MagicMock()
    mock_request.cookies = {}

    response = await auth_routes.auth_logout(mock_request)

    assert response.status_code == 302
    assert response.headers["location"] == "/"
    cookie_header = response.headers.get("set-cookie", "")
    assert "wos-session" in cookie_header


@pytest.mark.asyncio
async def test_auth_logout_with_session_redirects_to_workos(monkeypatch: pytest.MonkeyPatch) -> None:
    """Logout with valid session redirects to WorkOS logout URL."""
    mock_session = MagicMock()
    mock_session.get_logout_url.return_value = "https://auth.workos.com/logout?session_id=abc"

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(auth_routes.settings, "site_url", "https://localpulse.nl")

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "sealed-data"}

    response = await auth_routes.auth_logout(mock_request)

    assert response.status_code == 302
    assert response.headers["location"] == "https://auth.workos.com/logout?session_id=abc"
    mock_session.get_logout_url.assert_called_once_with(
        return_to="https://localpulse.nl",
    )


# ---------------------------------------------------------------------------
# auth_refresh tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auth_refresh_returns_new_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful refresh returns new access token and updates cookie."""
    mock_result = SimpleNamespace(
        authenticated=True,
        access_token="new-access-token",
        sealed_session="new-sealed-session",
        user=SimpleNamespace(
            email="test@example.com",
            created_at="2026-03-01T12:00:00Z",
            last_sign_in_at="2026-03-02T12:00:00Z",
        ),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(
        auth_routes,
        "resolve_user_from_access_token",
        AsyncMock(return_value={"id": "user-123", "email": "test@example.com"}),
    )

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}
    mock_response = MagicMock()

    result = await auth_routes.auth_refresh(mock_request, mock_response)

    assert result["access_token"] == "new-access-token"
    assert result["expires_in"] == 300
    assert result["user"] == {
        "id": "user-123",
        "email": "test@example.com",
        "created_at": "2026-03-01T12:00:00Z",
        "last_sign_in_at": "2026-03-02T12:00:00Z",
    }
    mock_response.set_cookie.assert_called_once()
    auth_routes.resolve_user_from_access_token.assert_awaited_once_with(
        "new-access-token",
        fallback_email="test@example.com",
    )


@pytest.mark.asyncio
async def test_auth_refresh_unseals_token_when_sdk_omits_top_level_access_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refresh supports newer workos-python responses without top-level access_token."""
    mock_result = SimpleNamespace(
        authenticated=True,
        sealed_session="new-sealed-session",
        user=SimpleNamespace(
            email="test@example.com",
            created_at="2026-03-01T12:00:00Z",
            last_sign_in_at="2026-03-02T12:00:00Z",
        ),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result
    mock_session.unseal_data.return_value = {"access_token": "sealed-access-token"}

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(
        auth_routes,
        "resolve_user_from_access_token",
        AsyncMock(return_value={"id": "user-123", "email": "test@example.com"}),
    )

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}
    mock_response = MagicMock()

    result = await auth_routes.auth_refresh(mock_request, mock_response)

    assert result["access_token"] == "sealed-access-token"
    mock_session.unseal_data.assert_called_once_with("new-sealed-session", "test-password")
    mock_response.set_cookie.assert_called_once()
    auth_routes.resolve_user_from_access_token.assert_awaited_once_with(
        "sealed-access-token",
        fallback_email="test@example.com",
    )


@pytest.mark.asyncio
async def test_auth_refresh_falls_back_to_manual_refresh_token_exchange(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refresh retries with the sealed session refresh_token when Session.refresh() blows up."""
    mock_session = MagicMock()
    mock_session.refresh.side_effect = AttributeError(
        "'RefreshWithSessionCookieSuccessResponse' object has no attribute 'access_token'"
    )
    mock_session.unseal_data.side_effect = [
        {"refresh_token": "refresh-token-123"},
    ]

    manual_refresh_result = SimpleNamespace(
        access_token="manual-access-token",
        sealed_session="manual-sealed-session",
        user=SimpleNamespace(
            email="test@example.com",
            created_at="2026-03-01T12:00:00Z",
            last_sign_in_at="2026-03-02T12:00:00Z",
        ),
    )

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    mock_client.user_management.authenticate_with_refresh_token.return_value = manual_refresh_result
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(
        auth_routes,
        "resolve_user_from_access_token",
        AsyncMock(return_value={"id": "user-123", "email": "test@example.com"}),
    )

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}
    mock_response = MagicMock()

    result = await auth_routes.auth_refresh(mock_request, mock_response)

    assert result["access_token"] == "manual-access-token"
    mock_client.user_management.authenticate_with_refresh_token.assert_called_once_with(
        refresh_token="refresh-token-123",
        session={"seal_session": True, "cookie_password": "test-password"},
    )
    mock_response.set_cookie.assert_called_once()
    auth_routes.resolve_user_from_access_token.assert_awaited_once_with(
        "manual-access-token",
        fallback_email="test@example.com",
    )


@pytest.mark.asyncio
async def test_auth_refresh_falls_back_to_verified_workos_claims_when_user_resolution_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refresh should stay authenticated when internal user resolution is unavailable."""
    mock_result = SimpleNamespace(
        authenticated=True,
        access_token="new-access-token",
        sealed_session="new-sealed-session",
        user=SimpleNamespace(
            id="workos-user-123",
            email="test@example.com",
            created_at="2026-03-01T12:00:00Z",
            last_sign_in_at="2026-03-02T12:00:00Z",
        ),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")

    resolve_user = AsyncMock(side_effect=RuntimeError("auth db unavailable"))
    verify_token = AsyncMock(
        return_value={
            "id": "workos-user-123",
            "workos_user_id": "workos-user-123",
            "email": "test@example.com",
        }
    )
    monkeypatch.setattr(auth_routes, "resolve_user_from_access_token", resolve_user)
    monkeypatch.setattr(auth_routes, "verify_workos_token", verify_token)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}
    mock_response = MagicMock()

    result = await auth_routes.auth_refresh(mock_request, mock_response)

    assert result["access_token"] == "new-access-token"
    assert result["user"] == {
        "id": "",
        "email": "test@example.com",
        "created_at": "2026-03-01T12:00:00Z",
        "last_sign_in_at": "2026-03-02T12:00:00Z",
    }
    mock_response.set_cookie.assert_called_once()
    resolve_user.assert_awaited_once_with(
        "new-access-token",
        fallback_email="test@example.com",
    )
    verify_token.assert_awaited_once_with("new-access-token")


@pytest.mark.asyncio
async def test_auth_refresh_invalid_refreshed_token_returns_204_without_claims_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """JWT validation failures should sign the user out instead of retrying claim fallback."""
    mock_result = SimpleNamespace(
        authenticated=True,
        access_token="new-access-token",
        sealed_session="new-sealed-session",
        user=SimpleNamespace(email="test@example.com"),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(
        auth_routes,
        "resolve_user_from_access_token",
        AsyncMock(side_effect=WorkOSTokenValidationError("Invalid iss claim")),
    )
    verify_token = AsyncMock()
    monkeypatch.setattr(auth_routes, "verify_workos_token", verify_token)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}

    response = await auth_routes.auth_refresh(mock_request, MagicMock())

    assert response.status_code == 204
    assert "wos-session=\"\"" in response.headers.get("set-cookie", "")
    verify_token.assert_not_awaited()


@pytest.mark.asyncio
async def test_auth_refresh_invalid_refreshed_token_does_not_set_new_cookie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid refreshed tokens should not write a fresh session cookie before sign-out."""
    mock_result = SimpleNamespace(
        authenticated=True,
        access_token="new-access-token",
        sealed_session="new-sealed-session",
        user=SimpleNamespace(email="test@example.com"),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    monkeypatch.setattr(
        auth_routes,
        "resolve_user_from_access_token",
        AsyncMock(side_effect=WorkOSTokenValidationError("Invalid iss claim")),
    )
    verify_token = AsyncMock()
    monkeypatch.setattr(auth_routes, "verify_workos_token", verify_token)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "old-sealed-session"}
    mock_response = MagicMock()

    response = await auth_routes.auth_refresh(mock_request, mock_response)

    assert response.status_code == 204
    mock_response.set_cookie.assert_not_called()
    verify_token.assert_not_awaited()


@pytest.mark.asyncio
async def test_auth_refresh_no_cookie_returns_204() -> None:
    """Missing session cookie returns 204 and clears the cookie."""
    mock_request = MagicMock()
    mock_request.cookies = {}
    response = await auth_routes.auth_refresh(mock_request, MagicMock())

    assert response.status_code == 204
    assert "wos-session=\"\"" in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_auth_refresh_expired_session_returns_204(monkeypatch: pytest.MonkeyPatch) -> None:
    """Expired session returns 204 and clears the cookie."""
    mock_result = SimpleNamespace(authenticated=False)
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "expired-session"}
    response = await auth_routes.auth_refresh(mock_request, MagicMock())

    assert response.status_code == 204
    assert "wos-session=\"\"" in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_auth_refresh_empty_reason_does_not_trigger_manual_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clean expiry responses with an empty reason should stay on the 204 path."""
    mock_result = SimpleNamespace(authenticated=False, reason="")
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")
    manual_refresh = MagicMock(side_effect=AssertionError("manual refresh should not run"))
    monkeypatch.setattr(auth_routes, "_refresh_session_via_refresh_token", manual_refresh)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "expired-session"}
    response = await auth_routes.auth_refresh(mock_request, MagicMock())

    assert response.status_code == 204
    manual_refresh.assert_not_called()


@pytest.mark.asyncio
async def test_auth_refresh_error_returns_204(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid session data returns 204 and clears the cookie."""
    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.side_effect = Exception("decryption failed")
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "corrupted-data"}
    response = await auth_routes.auth_refresh(mock_request, MagicMock())

    assert response.status_code == 204
    assert "wos-session=\"\"" in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_auth_refresh_requires_cookie_password(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing cookie password is a server misconfiguration, not a signed-out session."""
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", None)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "sealed-session"}

    with pytest.raises(HTTPException) as exc_info:
        await auth_routes.auth_refresh(mock_request, MagicMock())

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_auth_refresh_propagates_refresh_payload_shape_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Malformed refresh payloads should surface as server errors instead of 204."""
    mock_result = SimpleNamespace(
        authenticated=True,
        sealed_session="new-sealed-session",
        user=SimpleNamespace(email="test@example.com"),
    )
    mock_session = MagicMock()
    mock_session.refresh.return_value = mock_result
    mock_session.unseal_data = None

    mock_client = MagicMock()
    mock_client.user_management.load_sealed_session.return_value = mock_session
    monkeypatch.setattr(auth_routes, "_get_workos_client", lambda: mock_client)
    monkeypatch.setattr(auth_routes.settings, "workos_cookie_password", "test-password")

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "sealed-session"}

    with pytest.raises(HTTPException) as exc_info:
        await auth_routes.auth_refresh(mock_request, MagicMock())

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_get_auth_config_reports_session_cookie_presence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Auth config reports whether the request includes a WorkOS session cookie."""
    monkeypatch.setattr(
        auth_routes,
        "get_auth_config_values",
        lambda: AuthConfigValues(
            workos_client_id="client_test123",
            redirect_uri="https://localpulse.nl/auth/callback",
        ),
    )
    monkeypatch.setattr(auth_routes, "get_auth_bypass_user", lambda: None)
    monkeypatch.setattr(auth_routes.settings, "auth_bypass_token", None)

    mock_request = MagicMock()
    mock_request.cookies = {"wos-session": "sealed-session"}

    payload = await auth_routes.get_auth_config(mock_request)

    assert payload["session_cookie_present"] is True
    assert payload["workos_client_id"] == "client_test123"
