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

from local_pulse.public_runtime.api import route_constants

TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/localpulse"
STATIC_ASSET_PATH = "/static/images/poster-wall.jpg"
LOCAL_IMG_SRC_TOKEN = "http://127.0.0.1:*"
LOCALHOST_IMG_SRC_TOKEN = "http://localhost:*"
R2_PRECONNECT_ORIGIN = "https://pub-4d9c6122182048829bce73eacc0b75d1.r2.dev"


def _build_frontend_client(
    monkeypatch: pytest.MonkeyPatch, *, local_mode: bool = False
) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    if local_mode:
        monkeypatch.setenv("LOCAL_MODE", "true")
    else:
        monkeypatch.delenv("LOCAL_MODE", raising=False)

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
        "local_pulse.shared.sentry_config",
        "local_pulse.shared.fastapi_app",
        "local_pulse.public_runtime.main",
    ]
    for mod in modules_to_reload:
        if mod in sys.modules:
            monkeypatch.delitem(sys.modules, mod)

    frontend_main = importlib.import_module("local_pulse.public_runtime.main")

    return TestClient(frontend_main.app)


def test_static_asset_cache_control(monkeypatch: pytest.MonkeyPatch) -> None:
    """Static asset paths should include immutable Cache-Control headers."""
    client = _build_frontend_client(monkeypatch)
    response = client.get(STATIC_ASSET_PATH)

    assert response.headers.get("Cache-Control") == route_constants.STATIC_CACHE_CONTROL


def test_csp_allows_local_images_in_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOCAL_MODE should allow http://localhost and http://127.0.0.1 image sources."""
    client = _build_frontend_client(monkeypatch, local_mode=True)
    response = client.get(STATIC_ASSET_PATH)

    csp_header = response.headers.get("Content-Security-Policy", "")
    assert LOCAL_IMG_SRC_TOKEN in csp_header
    assert LOCALHOST_IMG_SRC_TOKEN in csp_header


def test_csp_allows_media_blobs(monkeypatch: pytest.MonkeyPatch) -> None:
    """CSP should allow blob media sources for video previews."""
    client = _build_frontend_client(monkeypatch)
    response = client.get(STATIC_ASSET_PATH)

    csp_header = response.headers.get("Content-Security-Policy", "")
    assert "media-src" in csp_header
    assert "blob:" in csp_header


def test_csp_allows_wasm_eval_for_mcp_highlighting(monkeypatch: pytest.MonkeyPatch) -> None:
    """CSP should allow wasm eval needed by Shiki on the MCP docs page."""
    client = _build_frontend_client(monkeypatch)
    response = client.get(STATIC_ASSET_PATH)

    csp_header = response.headers.get("Content-Security-Policy", "")
    assert "'wasm-unsafe-eval'" in csp_header


def test_csp_allows_r2_preconnect_origin_for_fetches(monkeypatch: pytest.MonkeyPatch) -> None:
    """CSP connect-src should cover the preconnected R2 image origin."""
    client = _build_frontend_client(monkeypatch)
    response = client.get(STATIC_ASSET_PATH)

    csp_header = response.headers.get("Content-Security-Policy", "")
    assert R2_PRECONNECT_ORIGIN in csp_header


def test_hsts_header_present_outside_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production-mode responses should emit HSTS."""
    client = _build_frontend_client(monkeypatch)
    response = client.get(STATIC_ASSET_PATH)

    assert (
        response.headers.get("Strict-Transport-Security")
        == "max-age=31536000; includeSubDomains; preload"
    )


def test_hsts_header_omitted_in_local_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOCAL_MODE should not advertise HSTS on plain HTTP responses."""
    client = _build_frontend_client(monkeypatch, local_mode=True)
    response = client.get(STATIC_ASSET_PATH)

    assert "Strict-Transport-Security" not in response.headers
