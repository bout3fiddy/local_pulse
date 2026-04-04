"""Tests for the enrichment worker HTTP API."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

POSTER_ID = "00000000-0000-0000-0000-000000000001"


@pytest.fixture
def api_client():
    from local_pulse.enrichment_worker import api as enrichment_api
    from local_pulse.enrichment_worker.api import app, get_worker, verify_enqueue_token

    worker = MagicMock()
    runner = MagicMock()
    runner.spawn = AsyncMock(return_value={"task_id": "task-1", "lineage_id": "lineage-1"})

    enrichment_api._worker = worker
    enrichment_api._runner = runner

    app.dependency_overrides[get_worker] = lambda: worker
    app.dependency_overrides[verify_enqueue_token] = lambda: "allowed@example.com"

    client = TestClient(app, raise_server_exceptions=False)
    yield client, worker, runner

    enrichment_api._worker = None
    enrichment_api._runner = None
    app.dependency_overrides.clear()


class TestEnqueueEndpoint:
    def test_enqueue_spawns_workflow_task(self, api_client) -> None:
        client, _worker, runner = api_client

        response = client.post("/enqueue", params={"poster_id": POSTER_ID})

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "spawned"
        assert payload["task_id"] == "task-1"
        assert payload["lineage_id"] == "lineage-1"
        runner.spawn.assert_awaited_once_with(POSTER_ID, reason="api_enqueue")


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
    from local_pulse.enrichment_worker.api import API_SERVICE_NAME, lifespan

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.verify_schema_current = AsyncMock()
    dummy_worker.shutdown = AsyncMock()
    dummy_worker.db_pool = MagicMock()
    dummy_worker.config = MagicMock()

    runner_instance = MagicMock()
    runner_instance.runtime.close = AsyncMock()

    with (
        patch("local_pulse.enrichment_worker.api.load_config", return_value=MagicMock()),
        patch("local_pulse.enrichment_worker.api.EnrichmentWorker", return_value=dummy_worker),
        patch("local_pulse.enrichment_worker.api.LocalEnrichmentRunner", return_value=runner_instance),
    ):
        enrichment_api._worker = None
        enrichment_api._runner = None
        async with lifespan(MagicMock()):
            assert enrichment_api._worker is dummy_worker
            assert enrichment_api._runner is runner_instance
            dummy_worker.verify_schema_current.assert_awaited_once_with(service_name=API_SERVICE_NAME)


@pytest.mark.asyncio
async def test_shutdown_calls_worker_shutdown() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api
    from local_pulse.enrichment_worker.api import lifespan

    dummy_worker = MagicMock()
    dummy_worker.initialize = AsyncMock()
    dummy_worker.verify_schema_current = AsyncMock()
    dummy_worker.shutdown = AsyncMock()
    dummy_worker.db_pool = MagicMock()
    dummy_worker.config = MagicMock()

    dummy_runner = MagicMock()
    dummy_runner.runtime.close = AsyncMock()

    with (
        patch("local_pulse.enrichment_worker.api.load_config", return_value=MagicMock()),
        patch("local_pulse.enrichment_worker.api.EnrichmentWorker", return_value=dummy_worker),
        patch("local_pulse.enrichment_worker.api.LocalEnrichmentRunner", return_value=dummy_runner),
    ):
        enrichment_api._worker = None
        enrichment_api._runner = None
        async with lifespan(MagicMock()):
            pass
        # After exiting lifespan, shutdown should have been called
        dummy_runner.runtime.close.assert_awaited_once()
        dummy_worker.shutdown.assert_awaited_once()


def test_get_worker_raises_when_uninitialized() -> None:
    from local_pulse.enrichment_worker import api as enrichment_api

    enrichment_api._worker = None

    with pytest.raises(HTTPException):
        enrichment_api.get_worker()
