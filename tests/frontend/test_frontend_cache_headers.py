"""
Tests for frontend cache-control headers.

Validates that static asset responses receive immutable cache headers.
"""

import importlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from apps.frontend.api import route_constants

TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/localpulse"
STATIC_ASSET_PATH = "/static/images/poster-wall.jpg"
LOCAL_IMG_SRC_TOKEN = "http://127.0.0.1:*"
LOCALHOST_IMG_SRC_TOKEN = "http://localhost:*"


def test_static_asset_cache_control(monkeypatch: pytest.MonkeyPatch) -> None:
    """Static asset paths should include immutable Cache-Control headers."""
    monkeypatch.setenv("SUPABASE_DATABASE_URL", TEST_DATABASE_URL)

    sentry_stub: Any = SimpleNamespace(init=lambda *args, **kwargs: None)
    integration_stub: Any = SimpleNamespace(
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
    for mod in modules_to_reload:
        if mod in sys.modules:
            monkeypatch.delitem(sys.modules, mod)

    frontend_main = importlib.import_module("apps.frontend.main")

    client = TestClient(frontend_main.app)
    response = client.get(STATIC_ASSET_PATH)

    assert response.headers.get("Cache-Control") == route_constants.STATIC_CACHE_CONTROL


def test_csp_allows_local_images_in_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOCAL_MODE should allow http://localhost and http://127.0.0.1 image sources."""
    monkeypatch.setenv("SUPABASE_DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("LOCAL_MODE", "true")

    sentry_stub: Any = SimpleNamespace(init=lambda *args, **kwargs: None)
    integration_stub: Any = SimpleNamespace(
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
    for mod in modules_to_reload:
        if mod in sys.modules:
            monkeypatch.delitem(sys.modules, mod)

    frontend_main = importlib.import_module("apps.frontend.main")

    client = TestClient(frontend_main.app)
    response = client.get(STATIC_ASSET_PATH)

    csp_header = response.headers.get("Content-Security-Policy", "")
    assert LOCAL_IMG_SRC_TOKEN in csp_header
    assert LOCALHOST_IMG_SRC_TOKEN in csp_header
