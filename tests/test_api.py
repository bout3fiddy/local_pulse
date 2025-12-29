"""
Test Suite for Enrichment API Authentication.

Tests the Pub/Sub authentication functions in apps/enrichment/api.py:
- verify_pubsub_token: OIDC JWT token verification
- _validate_auth_bypass_safety: Security validation for auth bypass
- _get_pubsub_service_account: Service account retrieval

Example Usage:
    uv run pytest tests/test_api.py -v
"""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from fastapi import HTTPException

# =============================================================================
# Test: verify_pubsub_token
# =============================================================================


class TestVerifyPubsubToken:
    """Tests for verify_pubsub_token async dependency."""

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_valid_token(self) -> None:
        """Happy path: valid OIDC token passes verification."""
        from apps.enrichment.api import verify_pubsub_token

        mock_claims = {
            "iss": "accounts.google.com",
            "email": "pubsub@project.iam.gserviceaccount.com",
            "email_verified": True,
        }

        with (
            patch("apps.enrichment.api._is_local_development_mode", return_value=False),
            patch(
                "apps.enrichment.api._get_pubsub_audience",
                return_value="https://service.run.app",
            ),
            patch(
                "apps.enrichment.api._get_pubsub_service_account",
                return_value="pubsub@project.iam.gserviceaccount.com",
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
        ):
            result = await verify_pubsub_token(authorization="Bearer valid-token")

        assert result is True

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_missing_header(self) -> None:
        """Raises 401 when Authorization header is missing."""
        from apps.enrichment.api import verify_pubsub_token

        with (
            patch("apps.enrichment.api._is_local_development_mode", return_value=False),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization=None)

        assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED
        assert "Missing Authorization header" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_invalid_format(self) -> None:
        """Raises 401 for non-Bearer authorization format."""
        from apps.enrichment.api import verify_pubsub_token

        with (
            patch("apps.enrichment.api._is_local_development_mode", return_value=False),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Basic sometoken")

        assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED
        assert "Invalid authorization format" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_invalid_issuer(self) -> None:
        """Raises 403 for wrong token issuer."""
        from apps.enrichment.api import verify_pubsub_token

        mock_claims = {
            "iss": "https://evil-issuer.com",
            "email": "pubsub@project.iam.gserviceaccount.com",
            "email_verified": True,
        }

        with (
            patch("apps.enrichment.api._is_local_development_mode", return_value=False),
            patch(
                "apps.enrichment.api._get_pubsub_audience",
                return_value="https://service.run.app",
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Bearer valid-token")

        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN
        assert "Invalid token issuer" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_wrong_service_account(self) -> None:
        """Raises 403 for unauthorized service account email."""
        from apps.enrichment.api import verify_pubsub_token

        mock_claims = {
            "iss": "accounts.google.com",
            "email": "wrong-account@other-project.iam.gserviceaccount.com",
            "email_verified": True,
        }

        with (
            patch("apps.enrichment.api._is_local_development_mode", return_value=False),
            patch(
                "apps.enrichment.api._get_pubsub_audience",
                return_value="https://service.run.app",
            ),
            patch(
                "apps.enrichment.api._get_pubsub_service_account",
                return_value="pubsub@project.iam.gserviceaccount.com",
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Bearer valid-token")

        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN
        assert "Unauthorized service account" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_local_dev_bypass(self) -> None:
        """Skips verification in local development mode with emulator."""
        from apps.enrichment.api import verify_pubsub_token

        with patch("apps.enrichment.api._is_local_development_mode", return_value=True):
            # Should not need any token validation - local dev mode bypasses
            result = await verify_pubsub_token(authorization=None)

        assert result is True


# =============================================================================
# Test: _validate_auth_bypass_safety
# =============================================================================


class TestValidateAuthBypassSafety:
    """Tests for _validate_auth_bypass_safety function."""

    def test_auth_bypass_without_emulator_raises_runtime_error(self) -> None:
        """Raises RuntimeError when SKIP_PUBSUB_AUTH=true without PUBSUB_EMULATOR_HOST."""
        from apps.enrichment.api import _validate_auth_bypass_safety

        with (
            patch("os.getenv") as mock_getenv,
            pytest.raises(RuntimeError) as exc_info,
        ):
            mock_getenv.side_effect = lambda key, default=None: {
                "SKIP_PUBSUB_AUTH": "true",
                "PUBSUB_EMULATOR_HOST": None,
            }.get(key, default)

            _validate_auth_bypass_safety()

        assert "SECURITY ERROR" in str(exc_info.value)
        assert "SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not" in str(exc_info.value)

    def test_auth_bypass_with_emulator_logs_warning(self) -> None:
        """Valid local dev config logs warning but does not raise."""
        from apps.enrichment.api import _validate_auth_bypass_safety

        with (
            patch("os.getenv") as mock_getenv,
            patch("apps.enrichment.api.logger") as mock_logger,
        ):
            mock_getenv.side_effect = lambda key, default=None: {
                "SKIP_PUBSUB_AUTH": "true",
                "PUBSUB_EMULATOR_HOST": "localhost:8085",
            }.get(key, default)

            # Should not raise - valid local dev config
            _validate_auth_bypass_safety()

            # Should log a warning
            mock_logger.warning.assert_called_once()
            warning_message = mock_logger.warning.call_args[0][0]
            assert "SECURITY WARNING" in warning_message
            assert "Pub/Sub authentication bypass is ACTIVE" in warning_message

    def test_auth_bypass_not_enabled_passes_silently(self) -> None:
        """No bypass enabled passes silently without error or warning."""
        from apps.enrichment.api import _validate_auth_bypass_safety

        with (
            patch("os.getenv") as mock_getenv,
            patch("apps.enrichment.api.logger") as mock_logger,
        ):
            mock_getenv.side_effect = lambda key, default=None: {
                "SKIP_PUBSUB_AUTH": "false",
                "PUBSUB_EMULATOR_HOST": None,
            }.get(key, default)

            # Should not raise
            _validate_auth_bypass_safety()

            # Should not log any warning
            mock_logger.warning.assert_not_called()


# =============================================================================
# Test: _get_pubsub_service_account
# =============================================================================


class TestGetPubsubServiceAccount:
    """Tests for _get_pubsub_service_account function."""

    def test_get_pubsub_service_account_returns_env_value(self) -> None:
        """Returns service account email from environment variable."""
        from apps.enrichment.api import _get_pubsub_service_account

        expected_email = "pubsub@my-project.iam.gserviceaccount.com"

        with patch("os.getenv", return_value=expected_email):
            result = _get_pubsub_service_account()

        assert result == expected_email

    def test_get_pubsub_service_account_missing_raises_503(self) -> None:
        """Raises HTTPException 503 when env var is not configured."""
        from apps.enrichment.api import _get_pubsub_service_account

        with (
            patch("os.getenv", return_value=None),
            pytest.raises(HTTPException) as exc_info,
        ):
            _get_pubsub_service_account()

        assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert (
            "PUBSUB_SERVICE_ACCOUNT_EMAIL environment variable not configured"
            in exc_info.value.detail
        )
