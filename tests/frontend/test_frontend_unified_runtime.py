"""Tests for unified public runtime wiring in frontend app."""


import importlib
import sys
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient


def _route_methods(app) -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for route in app.routes:
        methods = getattr(route, "methods", None)
        if not methods:
            continue
        for method in methods:
            routes.add((route.path, method))
    return routes


def _import_unified_frontend(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("UNIFIED_PUBLIC_RUNTIME", "1")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test-secret")

    sys.modules.pop("local_pulse.public_runtime.main", None)
    return importlib.import_module("local_pulse.public_runtime.main")


def test_unified_runtime_registers_ingestion_and_mcp_routes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frontend_main = _import_unified_frontend(monkeypatch)
    routes = _route_methods(frontend_main.app)

    expected = {
        ("/api/v1/upload", "POST"),
        ("/ingestion/api/v1/upload", "POST"),
        ("/mcp", "GET"),
        ("/mcp", "POST"),
        ("/mcp/health", "GET"),
    }
    missing = expected - routes
    assert not missing, f"Missing unified runtime routes: {sorted(missing)}"


def test_unified_runtime_invokes_ingestion_lifecycle_hooks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frontend_main = _import_unified_frontend(monkeypatch)

    from local_pulse.public_runtime.database import db as frontend_db

    ingestion_startup = AsyncMock(return_value=None)
    ingestion_shutdown = AsyncMock(return_value=None)
    shared_pool = object()
    monkeypatch.setattr(frontend_db, "pool", shared_pool)
    monkeypatch.setattr(frontend_db, "connect", AsyncMock(return_value=None))
    monkeypatch.setattr(frontend_db, "disconnect", AsyncMock(return_value=None))
    monkeypatch.setattr(frontend_main, "_ingestion_startup", ingestion_startup)
    monkeypatch.setattr(frontend_main, "_ingestion_shutdown", ingestion_shutdown)
    monkeypatch.setattr(frontend_main, "run_startup_migrations", AsyncMock(return_value=()))
    monkeypatch.setattr(frontend_main, "verify_schema_current", AsyncMock(return_value=None))

    with TestClient(frontend_main.app, raise_server_exceptions=False):
        pass

    ingestion_startup.assert_awaited_once_with(shared_pool)
    ingestion_shutdown.assert_awaited_once()
