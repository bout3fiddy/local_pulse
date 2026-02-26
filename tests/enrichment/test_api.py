"""
Test Suite for Enrichment API Authentication.

Tests the Pub/Sub authentication functions in services/enrichment-worker/api.py
(imported via the `local_pulse.enrichment_worker` compatibility shim):
- verify_pubsub_token: OIDC JWT token verification
- _validate_auth_bypass_safety: Security validation for auth bypass
- _get_pubsub_service_account: Service account retrieval

Example Usage:
    uv run pytest tests/test_api.py -v
"""

import os
from types import SimpleNamespace
from http import HTTPStatus
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterProcessingState
from local_pulse.pipeline.enrichment.services.enrichment_service import PipelineResult, StageResult
from local_pulse.pipeline.enrichment.services.pipeline_stage import PipelineStage

SERVICE_URL = "https://service.run.app"
SERVICE_ACCOUNT = "pubsub@project.iam.gserviceaccount.com"
EMULATOR_HOST = "localhost:8085"
SKIP_AUTH = True
POSTER_ID = "00000000-0000-0000-0000-000000000001"

# =============================================================================
# Test: verify_pubsub_token
# =============================================================================


class TestVerifyPubsubToken:
    """Tests for verify_pubsub_token async dependency."""

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_valid_token(self) -> None:
        """Happy path: valid OIDC token passes verification."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        mock_claims = {
            "iss": "accounts.google.com",
            "email": SERVICE_ACCOUNT,
            "email_verified": True,
        }

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_audience",
                return_value=SERVICE_URL,
            ),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_service_account",
                return_value=SERVICE_ACCOUNT,
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
        ):
            result = await verify_pubsub_token(authorization="Bearer valid-token")

        assert result is True

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_missing_header(self) -> None:
        """Raises 401 when Authorization header is missing."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization=None)

        assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED
        assert "Missing Authorization header" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_invalid_format(self) -> None:
        """Raises 401 for non-Bearer authorization format."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Basic sometoken")

        assert exc_info.value.status_code == HTTPStatus.UNAUTHORIZED
        assert "Invalid authorization format" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_invalid_issuer(self) -> None:
        """Raises 403 for wrong token issuer."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        mock_claims = {
            "iss": "https://evil-issuer.com",
            "email": SERVICE_ACCOUNT,
            "email_verified": True,
        }

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_audience",
                return_value=SERVICE_URL,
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
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        mock_claims = {
            "iss": "accounts.google.com",
            "email": "wrong-account@other-project.iam.gserviceaccount.com",
            "email_verified": True,
        }

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_audience",
                return_value=SERVICE_URL,
            ),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_service_account",
                return_value=SERVICE_ACCOUNT,
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Bearer valid-token")

        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN
        assert "Unauthorized service account" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_unverified_email(self) -> None:
        """Raises 403 when email_verified claim is false."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        mock_claims = {
            "iss": "accounts.google.com",
            "email": SERVICE_ACCOUNT,
            "email_verified": False,
        }

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_audience",
                return_value=SERVICE_URL,
            ),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_service_account",
                return_value=SERVICE_ACCOUNT,
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", return_value=mock_claims),
            patch("google.auth.transport.requests.Request"),
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Bearer valid-token")

        assert exc_info.value.status_code == HTTPStatus.FORBIDDEN
        assert "Email not verified" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_pubsub_token_handles_verification_failure(self) -> None:
        """Raises 503 when verifier dependency fails unexpectedly."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        with (
            patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=False),
            patch(
                "local_pulse.enrichment_worker.api._get_pubsub_audience",
                return_value=SERVICE_URL,
            ),
            patch("google.oauth2.id_token.verify_oauth2_token", side_effect=RuntimeError("bad")),
            patch("google.auth.transport.requests.Request"),
            patch("local_pulse.enrichment_worker.api.logger") as mock_logger,
            pytest.raises(HTTPException) as exc_info,
        ):
            await verify_pubsub_token(authorization="Bearer valid-token")

        assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
        assert "dependency failure" in exc_info.value.detail
        mock_logger.error.assert_called_once()
        mock_logger.warning.assert_not_called()
    @pytest.mark.asyncio
    async def test_verify_pubsub_token_local_dev_bypass(self) -> None:
        """Skips verification in local development mode with emulator."""
        from local_pulse.enrichment_worker.api import verify_pubsub_token

        with patch("local_pulse.enrichment_worker.api._is_local_development_mode", return_value=True):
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
        from local_pulse.enrichment_worker.api import _validate_auth_bypass_safety

        with (
            patch.dict(os.environ, {"SKIP_PUBSUB_AUTH": "true"}, clear=True),
            pytest.raises(RuntimeError) as exc_info,
        ):
            _validate_auth_bypass_safety()

        assert "SECURITY ERROR" in str(exc_info.value)
        assert "SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not" in str(exc_info.value)

    def test_auth_bypass_with_emulator_logs_warning(self) -> None:
        """Valid local dev config logs warning but does not raise."""
        from local_pulse.enrichment_worker.api import _validate_auth_bypass_safety

        with (
            patch.dict(
                os.environ,
                {"SKIP_PUBSUB_AUTH": "true", "PUBSUB_EMULATOR_HOST": "localhost:8085"},
                clear=True,
            ),
            patch("local_pulse.enrichment_worker.api.logger") as mock_logger,
        ):
            _validate_auth_bypass_safety()

            mock_logger.warning.assert_called_once()
            warning_message = mock_logger.warning.call_args[0][0]
            assert "SECURITY WARNING" in warning_message
            assert "Pub/Sub authentication bypass is ACTIVE" in warning_message

    def test_auth_bypass_not_enabled_passes_silently(self) -> None:
        """No bypass enabled passes silently without error or warning."""
        from local_pulse.enrichment_worker.api import _validate_auth_bypass_safety

        with (
            patch.dict(os.environ, {"SKIP_PUBSUB_AUTH": "false"}, clear=True),
            patch("local_pulse.enrichment_worker.api.logger") as mock_logger,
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
        from local_pulse.enrichment_worker.api import _get_pubsub_service_account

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
        from local_pulse.enrichment_worker.api import _get_pubsub_service_account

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


class TestGetPubsubAudience:
    """Tests for _get_pubsub_audience function."""

    def test_get_pubsub_audience_returns_value(self) -> None:
        from local_pulse.enrichment_worker.api import _get_pubsub_audience

        with patch("local_pulse.enrichment_worker.api.settings.pubsub_audience", SERVICE_URL):
            result = _get_pubsub_audience()

        assert result == SERVICE_URL

    def test_get_pubsub_audience_missing_raises(self) -> None:
        from local_pulse.enrichment_worker.api import _get_pubsub_audience

        with (
            patch("local_pulse.enrichment_worker.api.settings.pubsub_audience", None),
            pytest.raises(HTTPException) as exc_info,
        ):
            _get_pubsub_audience()

        assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE


# =============================================================================
# Test: pubsub_push_handler
# =============================================================================


@pytest.fixture
def pubsub_client():
    from local_pulse.enrichment_worker.api import app, get_enrichment_runner, get_worker, verify_pubsub_token

    runner = MagicMock()
    runner.run = AsyncMock()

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
    app.dependency_overrides[get_enrichment_runner] = lambda: runner
    app.dependency_overrides[get_worker] = lambda: worker

    client = TestClient(app, raise_server_exceptions=False)
    yield client, runner, worker

    app.dependency_overrides.clear()


class TestPubsubPushHandler:
    def test_pubsub_push_handler_missing_poster_id_returns_ignored(self, pubsub_client) -> None:
        client, _runner, worker = pubsub_client

        response = client.post("/pubsub-push", json={"message": {"attributes": {}}})

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {"status": "ignored", "reason": "missing_poster_id"}
        assert worker.stats["failed"] == 0
        assert worker.stats["successful"] == 0

    def test_pubsub_push_handler_invalid_json_returns_ignored(self, pubsub_client) -> None:
        client, _runner, worker = pubsub_client

        response = client.post("/pubsub-push", data="{invalid-json")

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {"status": "ignored", "reason": "invalid_json"}
        assert worker.stats["failed"] == 0
        assert worker.stats["successful"] == 0

    def test_pubsub_push_handler_pipeline_failure_marks_failed(self, pubsub_client) -> None:
        client, runner, worker = pubsub_client

        poster_id = "11111111-1111-1111-1111-111111111111"
        runner.run.return_value = PipelineResult(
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
        runner.run.assert_awaited_once_with(poster_id)

    def test_pubsub_push_handler_partial_success_returns_partial(self, pubsub_client) -> None:
        client, runner, worker = pubsub_client

        poster_id = "22222222-2222-2222-2222-222222222222"
        runner.run.return_value = PipelineResult(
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
        runner.run.assert_awaited_once_with(poster_id)

    def test_pubsub_push_handler_success_returns_success(self, pubsub_client) -> None:
        client, runner, worker = pubsub_client

        poster_id = "33333333-3333-3333-3333-333333333333"
        runner.run.return_value = PipelineResult(
            poster_id=poster_id,
            success=True,
            stages_completed=[PipelineStage.COMPILATION],
            stage_results={},
            final_error=None,
        )

        response = client.post(
            "/pubsub-push",
            json={"message": {"attributes": {"poster_id": poster_id}}},
        )

        assert response.status_code == HTTPStatus.OK
        payload = response.json()
        assert payload["status"] == "success"
        assert worker.stats["successful"] == 1
        runner.run.assert_awaited_once_with(poster_id)

    def test_pubsub_push_handler_skips_compiled(self, pubsub_client) -> None:
        client, runner, worker = pubsub_client

        worker.poster_repository.get_processing_state = AsyncMock(
            return_value=PosterProcessingState(
                status="compiled",
                compiled_pulse_script="script",
                compiled_at=None,
            )
        )

        poster_id = "44444444-4444-4444-4444-444444444444"
        response = client.post(
            "/pubsub-push",
            json={"message": {"attributes": {"poster_id": poster_id}}},
        )

        assert response.status_code == HTTPStatus.OK
        payload = response.json()
        assert payload["status"] == "ignored"
        runner.run.assert_not_awaited()


def test_is_local_development_mode_requires_emulator() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    settings_with_emulator = SimpleNamespace(
        skip_pubsub_auth=SKIP_AUTH,
        pubsub_emulator_host=EMULATOR_HOST,
    )
    settings_without_emulator = SimpleNamespace(
        skip_pubsub_auth=SKIP_AUTH,
        pubsub_emulator_host=None,
    )

    with patch.object(enrichment_api, "settings", settings_with_emulator):
        assert enrichment_api._is_local_development_mode() is True

    with patch.object(enrichment_api, "settings", settings_without_emulator):
        assert enrichment_api._is_local_development_mode() is False


def test_get_pubsub_service_account_raises_when_missing() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    with patch.object(
        enrichment_api,
        "settings",
        SimpleNamespace(pubsub_service_account_email=None),
    ):
        with pytest.raises(HTTPException) as exc_info:
            enrichment_api._get_pubsub_service_account()

    assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE


def test_get_pubsub_audience_raises_when_missing() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    with patch.object(
        enrichment_api,
        "settings",
        SimpleNamespace(pubsub_audience=None),
    ):
        with pytest.raises(HTTPException) as exc_info:
            enrichment_api._get_pubsub_audience()

    assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE


@pytest.mark.asyncio
async def test_startup_initializes_worker_and_service() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.db_pool = MagicMock()
    dummy_worker.config = MagicMock()

    runner_instance = MagicMock()

    with (
        patch("local_pulse.enrichment_worker.api._validate_auth_bypass_safety"),
        patch("local_pulse.enrichment_worker.api.load_config", return_value=MagicMock()),
        patch("local_pulse.enrichment_worker.api.EnrichmentWorker", return_value=dummy_worker),
        patch("local_pulse.enrichment_worker.api.LocalEnrichmentRunner", return_value=runner_instance),
    ):
        enrichment_api._worker = None
        enrichment_api._runner = None
        await enrichment_api.startup()

    assert enrichment_api._worker is dummy_worker
    assert enrichment_api._runner is runner_instance


@pytest.mark.asyncio
async def test_shutdown_calls_worker_shutdown() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    dummy_worker = MagicMock()
    dummy_worker.shutdown = AsyncMock()

    enrichment_api._worker = dummy_worker
    await enrichment_api.shutdown()

    dummy_worker.shutdown.assert_awaited_once()


def test_get_worker_and_service_raise_when_uninitialized() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    enrichment_api._worker = None
    enrichment_api._runner = None

    with pytest.raises(HTTPException):
        enrichment_api.get_worker()

    with pytest.raises(HTTPException):
        enrichment_api.get_enrichment_runner()
