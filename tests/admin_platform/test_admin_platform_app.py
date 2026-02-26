"""Tests for admin platform app behavior and routing."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from local_pulse.admin_platform.api import auth as auth_module
from local_pulse.admin_platform.analytics_platform.services.metrics_registry import average_retention
from local_pulse.admin_platform.api.dependencies import get_analytics_reader


class StubAnalyticsReader:
    async def fetch_daily_engagement(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_mau(self, start, end) -> int:
        return 0

    async def fetch_wau_series(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_session_rollups(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_engagement_by_weekday(self, start, end) -> list[dict[str, Any]]:
        return []

    async def fetch_engagement_by_hour(self, start, end) -> list[dict[str, Any]]:
        return []

    async def fetch_churn(self, prev_start, prev_end, curr_start, curr_end) -> int:
        return 0

    async def fetch_funnel_search_view_like(self, start, end) -> dict[str, int]:
        return {"searched": 0, "viewed": 0, "liked": 0}

    async def fetch_funnel_upload(self, start, end) -> dict[str, int]:
        return {"started": 0, "completed": 0}

    async def fetch_top_queries(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_top_posters(self, week_start, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_retention(self, start, end) -> list[dict[str, Any]]:
        return []

    async def fetch_sentry_project_stats(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_sentry_top_issues(self, day, limit: int = 20) -> list[dict[str, Any]]:
        return []

    async def fetch_costs_daily(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_costs_breakdown(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_openrouter_usage(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_openrouter_calls(
        self, start_date, end_date, limit: int = 50
    ) -> list[dict[str, Any]]:
        return []

    async def fetch_gcp_costs_preview(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_ga_acquisition_daily(self, start_date, end_date) -> list[dict[str, Any]]:
        return []

    async def fetch_ga_acquisition_channels(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []

    async def fetch_ga_geo_device(self, day, limit: int = 50) -> list[dict[str, Any]]:
        return []


def _load_admin_app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, local_mode: bool) -> TestClient:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (dist_dir / "index.html").write_text("<html>ok</html>")
    (assets_dir / "hello.txt").write_text("hello")

    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://test")
    monkeypatch.setenv("SUPABASE_URL", "http://127.0.0.1:54321")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "test")
    monkeypatch.setenv("ADMIN_ANALYTICS_DIST_DIR", str(dist_dir))
    monkeypatch.setenv("LOCAL_MODE", "true" if local_mode else "false")
    monkeypatch.setenv("AUTH_BYPASS", "true" if local_mode else "false")
    if local_mode:
        monkeypatch.setenv("AUTH_BYPASS_USER_EMAIL", "admin@example.com")
        monkeypatch.setenv("AUTH_BYPASS_USER_ID", "local-admin")
        monkeypatch.setenv("AUTH_BYPASS_IN_TESTS", "true")
    else:
        monkeypatch.setenv("ENVIRONMENT", "production")

    for module_name in (
        "local_pulse.admin_platform.main",
        "local_pulse.admin_platform.config",
        "local_pulse.admin_platform.api",
        "local_pulse.admin_platform.api.analytics_routes",
        "local_pulse.admin_platform.api.dependencies",
        "local_pulse.admin_platform.api.auth",
        "local_pulse.admin_platform.api.health_routes",
        "local_pulse.admin_platform.api.auth_routes",
        "local_pulse.admin_platform.analytics_platform.services.metrics_registry",
        "local_pulse.shared.settings",
    ):
        sys.modules.pop(module_name, None)

    module = importlib.import_module("local_pulse.admin_platform.main")
    monkeypatch.setattr(module.db, "connect", AsyncMock())
    monkeypatch.setattr(module.db, "disconnect", AsyncMock())

    return TestClient(module.app, raise_server_exceptions=False)


def test_admin_spa_blocks_path_traversal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _load_admin_app(monkeypatch, tmp_path, local_mode=True)
    import local_pulse.admin_platform.main as main_module

    assert main_module._resolve_admin_asset_path("../../../../proc/self/environ") is None

    asset_response = client.get("/assets/hello.txt")
    assert asset_response.status_code == 200
    assert asset_response.text == "hello"


def test_docs_disabled_outside_local_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _load_admin_app(monkeypatch, tmp_path, local_mode=False)
    response = client.get("/docs")
    assert response.status_code == 404


def test_health_endpoint_hides_exception_detail(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _load_admin_app(monkeypatch, tmp_path, local_mode=True)
    import local_pulse.admin_platform.main as main_module

    from unittest.mock import MagicMock

    mock_pool = MagicMock()
    acquire_cm = AsyncMock()
    acquire_cm.__aenter__.side_effect = RuntimeError("db down")
    acquire_cm.__aexit__.return_value = None
    mock_pool.acquire.return_value = acquire_cm
    main_module.db.pool = mock_pool

    response = client.get("/health")
    payload = response.json()

    assert payload["database"] == "error"
    assert "db down" not in response.text


def test_overview_rejects_days_over_max(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    client = _load_admin_app(monkeypatch, tmp_path, local_mode=True)
    # Import fresh after module reload to get the correct function reference
    from local_pulse.admin_platform.api.dependencies import get_analytics_reader as fresh_dep
    client.app.dependency_overrides[fresh_dep] = lambda: StubAnalyticsReader()
    response = client.get("/api/analytics/overview?days=91")
    assert response.status_code == 422


def test_weighted_retention_average() -> None:
    cohorts = [
        {"cohort_size": 10, "d7": 5},
        {"cohort_size": 100, "d7": 30},
    ]
    assert average_retention(cohorts, "d7") == pytest.approx(35 / 110)


@pytest.mark.asyncio
async def test_admin_allowlist_allows_matching_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_MODE", "false")
    monkeypatch.setenv("AUTH_BYPASS", "false")
    monkeypatch.setenv("ANALYTICS_ADMIN_ALLOWLIST", "allow@example.com")
    monkeypatch.setattr(
        auth_module, "get_current_user", AsyncMock(return_value={"email": "allow@example.com"})
    )

    user = await auth_module.require_admin_user("Bearer test")
    assert user["email"] == "allow@example.com"


@pytest.mark.asyncio
async def test_admin_allowlist_denies_other_email(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_MODE", "false")
    monkeypatch.setenv("AUTH_BYPASS", "false")
    monkeypatch.setenv("ANALYTICS_ADMIN_ALLOWLIST", "allow@example.com")
    monkeypatch.setattr(
        auth_module, "get_current_user", AsyncMock(return_value={"email": "deny@example.com"})
    )

    with pytest.raises(HTTPException) as excinfo:
        await auth_module.require_admin_user("Bearer test")
    assert excinfo.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_allowlist_denies_when_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_MODE", "false")
    monkeypatch.setenv("AUTH_BYPASS", "false")
    monkeypatch.setenv("ANALYTICS_ADMIN_ALLOWLIST", "")
    monkeypatch.setattr(
        auth_module, "get_current_user", AsyncMock(return_value={"email": "allow@example.com"})
    )

    with pytest.raises(HTTPException) as excinfo:
        await auth_module.require_admin_user("Bearer test")
    assert excinfo.value.status_code == 403


def test_dashboard_range_options_include_90_days() -> None:
    ranges_path = Path("services/admin-platform/src/constants/ranges.ts")
    content = ranges_path.read_text()
    assert "90D" in content
    assert "value: 90" in content
