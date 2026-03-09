"""
Test Suite for Enrichment API.

Tests the Pub/Sub authentication functions in local_pulse.enrichment_worker.api:
- verify_pubsub_token: OIDC JWT token verification
- _validate_auth_bypass_safety: Security validation for auth bypass
- _get_pubsub_service_account: Service account retrieval

Example Usage:
    uv run pytest tests/enrichment/test_api.py -v
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

POSTER_ID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def api_client():
    from local_pulse.enrichment_worker.api import app, get_worker, verify_enqueue_token

    worker = MagicMock()
    worker.db_pool = MagicMock()

    app.dependency_overrides[get_worker] = lambda: worker
    app.dependency_overrides[verify_enqueue_token] = lambda: "allowed@example.com"

    client = TestClient(app, raise_server_exceptions=False)
    yield client, worker

    app.dependency_overrides.clear()


class TestEnqueueEndpoint:
    def test_enqueue_returns_job_id(self, api_client) -> None:
        client, worker = api_client

        conn = MagicMock()
        conn.fetchval = AsyncMock(return_value=42)

        class AcquireContextManager:
            async def __aenter__(self):
                return conn

            async def __aexit__(self, *args):
                return False

        worker.db_pool.acquire.return_value = AcquireContextManager()

        response = client.post("/enqueue", params={"poster_id": POSTER_ID})

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "enqueued"
        assert payload["job_id"] == "42"
        conn.fetchval.assert_awaited_once()
        sql_arg = conn.fetchval.await_args.args[0]
        assert "INSERT INTO enrichment_jobs" in sql_arg
        assert str(conn.fetchval.await_args.args[1]) == POSTER_ID


class TestHealthEndpoint:
    def test_health_returns_status(self) -> None:
        from local_pulse.enrichment_worker.api import app

        client = TestClient(app)
        response = client.get("/health")

        assert response.status_code == 200
        payload = response.json()
        assert "status" in payload
        assert "worker_initialized" in payload
        assert "service_initialized" in payload


@pytest.mark.asyncio
async def test_startup_initializes_worker_and_service() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.verify_schema_current = AsyncMock()
    dummy_worker.start_job_queue = AsyncMock()
    dummy_worker.db_pool = MagicMock()
    dummy_worker.config = MagicMock()

    runner_instance = MagicMock()

    with (
        patch("local_pulse.enrichment_worker.api.load_config", return_value=MagicMock()),
        patch("local_pulse.enrichment_worker.api.EnrichmentWorker", return_value=dummy_worker),
        patch("local_pulse.enrichment_worker.api.LocalEnrichmentRunner", return_value=runner_instance),
    ):
        enrichment_api._worker = None
        enrichment_api._runner = None
        await enrichment_api.startup()

    assert enrichment_api._worker is dummy_worker
    assert enrichment_api._runner is runner_instance
    dummy_worker.verify_schema_current.assert_awaited_once_with(service_name="enrichment-worker")
    dummy_worker.start_job_queue.assert_not_called()


@pytest.mark.asyncio
async def test_shutdown_calls_worker_shutdown() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    dummy_worker = MagicMock()
    dummy_worker.shutdown = AsyncMock()

    enrichment_api._worker = dummy_worker
    await enrichment_api.shutdown()

    dummy_worker.shutdown.assert_awaited_once()


def test_get_worker_raises_when_uninitialized() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    enrichment_api._worker = None

    with pytest.raises(HTTPException):
        enrichment_api.get_worker()
