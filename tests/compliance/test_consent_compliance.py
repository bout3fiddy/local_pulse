"""Compliance tests for consent storage and cookies."""


import hashlib
import importlib
import sys
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

TEST_DATABASE_URL = "postgresql://user:pass@localhost:5432/localpulse"
TEST_TOKEN = "test-consent-token"


def _load_frontend_app(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("SITE_URL", "http://testserver")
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
        "local_pulse.public_runtime.api.consent_routes",
        "local_pulse.public_runtime.main",
    ]
    for mod in modules_to_reload:
        if mod in sys.modules:
            monkeypatch.delitem(sys.modules, mod)

    frontend_main = importlib.import_module("local_pulse.public_runtime.main")
    return TestClient(frontend_main.app)


def test_consent_cookie_is_http_only_and_secure(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _load_frontend_app(monkeypatch)

    consent_routes = importlib.import_module("local_pulse.public_runtime.api.consent_routes")
    mock_record = AsyncMock(
        return_value={
            "created_at": datetime(2026, 1, 5, tzinfo=timezone.utc),
            "consent_version": consent_routes.CONSENT_VERSION,
            "analytics_level": "minimal",
        }
    )
    monkeypatch.setattr(consent_routes.db, "record_consent", mock_record)
    monkeypatch.setattr(consent_routes.secrets, "token_urlsafe", lambda *_: TEST_TOKEN)

    response = client.post(
        "/api/consent",
        json={"analytics": "minimal"},
    )

    assert response.status_code == 200
    set_cookie = response.headers.get("set-cookie", "")
    assert consent_routes.settings.consent_cookie_name in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite" in set_cookie
    assert "Max-Age" in set_cookie

    expected_hash = hashlib.sha256(TEST_TOKEN.encode("utf-8")).hexdigest()
    record_payload = mock_record.await_args.args[0]
    assert record_payload["token_hash"] == expected_hash
    assert record_payload["analytics_level"] == "minimal"


def test_consent_status_reads_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _load_frontend_app(monkeypatch)

    consent_routes = importlib.import_module("local_pulse.public_runtime.api.consent_routes")
    mock_fetch = AsyncMock(
        return_value={
            "created_at": datetime(2026, 1, 5, tzinfo=timezone.utc),
            "consent_version": consent_routes.CONSENT_VERSION,
            "analytics_level": "full",
        }
    )
    monkeypatch.setattr(consent_routes.db, "fetch_consent_by_token_hash", mock_fetch)

    response = client.get(
        "/api/consent",
        cookies={consent_routes.settings.consent_cookie_name: TEST_TOKEN},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["preferences"]["analytics"] == "full"

    expected_hash = hashlib.sha256(TEST_TOKEN.encode("utf-8")).hexdigest()
    mock_fetch.assert_awaited_once_with(expected_hash)
