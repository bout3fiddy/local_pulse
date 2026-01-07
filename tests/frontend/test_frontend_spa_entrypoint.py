"""Tests for serving the frontend SPA entrypoint."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


def test_frontend_root_serves_index(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Root path should serve the SPA index.html."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html>Local Pulse</html>", encoding="utf-8")

    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist_dir))
    monkeypatch.setenv("VISUAL_TEST_MODE", "true")
    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")

    sentry_stub = SimpleNamespace(init=lambda *args, **kwargs: None)
    integration_stub = SimpleNamespace(
        FastApiIntegration=lambda *args, **kwargs: object(),
        StarletteIntegration=lambda *args, **kwargs: object(),
        LoggingIntegration=lambda *args, **kwargs: object(),
    )
    monkeypatch.setitem(sys.modules, "sentry_sdk", sentry_stub)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations.fastapi", integration_stub)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations.starlette", integration_stub)
    monkeypatch.setitem(sys.modules, "sentry_sdk.integrations.logging", integration_stub)

    modules_to_reload = [
        "apps.shared.sentry_config",
        "apps.shared.fastapi_app",
        "apps.frontend.main",
    ]
    for module_name in modules_to_reload:
        if module_name in sys.modules:
            monkeypatch.delitem(sys.modules, module_name)

    frontend_main = importlib.import_module("apps.frontend.main")
    client = TestClient(frontend_main.app)

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
