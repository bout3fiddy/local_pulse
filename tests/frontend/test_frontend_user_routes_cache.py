"""Tests for user route cache headers."""


import importlib
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/localpulse"


def _load_frontend_app(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("VISUAL_TEST_MODE", "true")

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
        "local_pulse.shared.sentry_config",
        "local_pulse.shared.fastapi_app",
        "local_pulse.public_runtime.api.user_routes",
        "local_pulse.public_runtime.main",
    ]
    for mod in modules_to_reload:
        if mod in sys.modules:
            monkeypatch.delitem(sys.modules, mod)

    frontend_main = importlib.import_module("local_pulse.public_runtime.main")
    return TestClient(frontend_main.app)


def test_users_me_has_no_cache_control(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _load_frontend_app(monkeypatch)

    user_routes = importlib.import_module("local_pulse.public_runtime.api.user_routes")
    monkeypatch.setattr(
        user_routes.db,
        "get_user_profile",
        AsyncMock(return_value={"display_name": "Test User", "avatar_url": None}),
    )

    fake_like_service = MagicMock()
    fake_like_service.get_user_likes = AsyncMock(return_value=[])
    client.app.dependency_overrides[user_routes.get_like_service] = lambda: fake_like_service
    client.app.dependency_overrides[user_routes.get_current_user] = lambda: {
        "id": "user-1",
        "email": "test@example.com",
        "user_metadata": {},
    }

    response = client.get("/api/users/me")

    assert response.status_code == 200
    assert response.headers.get("Cache-Control") is None
