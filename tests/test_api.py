"""
Test Suite for Enrichment API Authentication.

Tests the Pub/Sub authentication functions in apps/enrichment/api.py:
- verify_pubsub_token: OIDC JWT token verification
- _validate_auth_bypass_safety: Security validation for auth bypass
- _get_pubsub_service_account: Service account retrieval

Example Usage:
    uv run pytest tests/test_api.py -v
"""

import os
from http import HTTPStatus
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from apps.enrichment.repositories.poster_repository import PosterProcessingState
from apps.enrichment.services.enrichment_service import PipelineResult, StageResult
from apps.enrichment.services.pipeline_stage import PipelineStage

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
            patch.dict(os.environ, {"SKIP_PUBSUB_AUTH": "true"}, clear=True),
            pytest.raises(RuntimeError) as exc_info,
        ):
            _validate_auth_bypass_safety()

        assert "SECURITY ERROR" in str(exc_info.value)
        assert "SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not" in str(exc_info.value)

    def test_auth_bypass_with_emulator_logs_warning(self) -> None:
        """Valid local dev config logs warning but does not raise."""
        from apps.enrichment.api import _validate_auth_bypass_safety

        with (
            patch.dict(
                os.environ,
                {"SKIP_PUBSUB_AUTH": "true", "PUBSUB_EMULATOR_HOST": "localhost:8085"},
                clear=True,
            ),
            patch("apps.enrichment.api.logger") as mock_logger,
        ):
            _validate_auth_bypass_safety()

            mock_logger.warning.assert_called_once()
            warning_message = mock_logger.warning.call_args[0][0]
            assert "SECURITY WARNING" in warning_message
            assert "Pub/Sub authentication bypass is ACTIVE" in warning_message

    def test_auth_bypass_not_enabled_passes_silently(self) -> None:
        """No bypass enabled passes silently without error or warning."""
        from apps.enrichment.api import _validate_auth_bypass_safety

        with (
            patch.dict(os.environ, {"SKIP_PUBSUB_AUTH": "false"}, clear=True),
            patch("apps.enrichment.api.logger") as mock_logger,
        ):
            _validate_auth_bypass_safety()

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

        with patch.dict(
            os.environ,
            {"PUBSUB_SERVICE_ACCOUNT_EMAIL": expected_email},
            clear=True,
        ):
            result = _get_pubsub_service_account()

        assert result == expected_email

    def test_get_pubsub_service_account_missing_raises_503(self) -> None:
        """Raises HTTPException 503 when env var is not configured."""
        from apps.enrichment.api import _get_pubsub_service_account

        with (
            patch.dict(os.environ, {}, clear=True),
            pytest.raises(HTTPException) as exc_info,
        ):
            _get_pubsub_service_account()

        assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert (
            "PUBSUB_SERVICE_ACCOUNT_EMAIL environment variable not configured"
            in exc_info.value.detail
        )


# =============================================================================
# Test: pubsub_push_handler
# =============================================================================


@pytest.fixture
def pubsub_client():
    from apps.enrichment.api import app, get_enrichment_service, get_worker, verify_pubsub_token

    service = MagicMock()
    service.run_pipeline = AsyncMock()
    service.mark_failed = AsyncMock()

    worker = MagicMock()
    worker.stats = {"successful": 0, "failed": 0}
    worker.poster_repository = MagicMock()
    worker.poster_repository.get_processing_state = AsyncMock(
        return_value=PosterProcessingState(
            status="pending_enrichment",
            compiled_pulse_script=None,
            compiled_at=None,
        )
    )

    app.dependency_overrides[verify_pubsub_token] = lambda: True
    app.dependency_overrides[get_enrichment_service] = lambda: service
    app.dependency_overrides[get_worker] = lambda: worker

    client = TestClient(app, raise_server_exceptions=False)
    yield client, service, worker

    app.dependency_overrides.clear()


class TestPubsubPushHandler:
    def test_pubsub_push_handler_missing_poster_id_returns_ignored(self, pubsub_client) -> None:
        client, service, worker = pubsub_client

        response = client.post("/pubsub-push", json={"message": {"attributes": {}}})

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert response.json() == {"detail": "Invalid Pub/Sub payload"}
        assert worker.stats["failed"] == 0
        assert worker.stats["successful"] == 0

    def test_pubsub_push_handler_pipeline_failure_marks_failed(self, pubsub_client) -> None:
        client, service, worker = pubsub_client

        poster_id = "11111111-1111-1111-1111-111111111111"
        service.run_pipeline.return_value = PipelineResult(
            poster_id=poster_id,
            success=False,
            stages_completed=[],
            stage_results={
                PipelineStage.VISION_ANALYSIS: StageResult(
                    stage=PipelineStage.VISION_ANALYSIS,
                    success=False,
                    processing_time=0.1,
                    error="Vision failed",
                )
            },
            final_error="Vision failed",
        )

        response = client.post(
            "/pubsub-push",
            json={"message": {"attributes": {"poster_id": poster_id}}},
        )

        assert response.status_code == HTTPStatus.OK
        payload = response.json()
        assert payload["status"] == "failed"
        assert worker.stats["failed"] == 1
        service.mark_failed.assert_awaited_once()

    def test_pubsub_push_handler_partial_success_returns_partial(self, pubsub_client) -> None:
        client, service, worker = pubsub_client

        poster_id = "22222222-2222-2222-2222-222222222222"
        service.run_pipeline.return_value = PipelineResult(
            poster_id=poster_id,
            success=False,
            stages_completed=[PipelineStage.VISION_ANALYSIS],
            stage_results={
                PipelineStage.VISION_ANALYSIS: StageResult(
                    stage=PipelineStage.VISION_ANALYSIS,
                    success=True,
                    processing_time=0.2,
                ),
                PipelineStage.ENTITY_ENRICHMENT: StageResult(
                    stage=PipelineStage.ENTITY_ENRICHMENT,
                    success=False,
                    processing_time=0.3,
                    error="Enrichment failed",
                ),
            },
            final_error="Enrichment failed",
        )

        response = client.post(
            "/pubsub-push",
            json={"message": {"attributes": {"poster_id": poster_id}}},
        )

        assert response.status_code == HTTPStatus.OK
        payload = response.json()
        assert payload["status"] == "partial"
        assert worker.stats["failed"] == 1
