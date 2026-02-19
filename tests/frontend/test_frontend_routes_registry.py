"""Tests to ensure frontend routes remain registered after refactors."""

import importlib
import sys

import pytest


def _route_methods(app) -> set[tuple[str, str]]:
    routes: set[tuple[str, str]] = set()
    for route in app.routes:
        methods = getattr(route, "methods", None)
        if not methods:
            continue
        for method in methods:
            routes.add((route.path, method))
    return routes


def test_frontend_route_registry_contains_core_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/db")

    if "apps.frontend.main" in sys.modules:
        monkeypatch.delitem(sys.modules, "apps.frontend.main")

    frontend_main = importlib.import_module("apps.frontend.main")
    routes = _route_methods(frontend_main.app)

    expected = {
        ("/api/auth/config", "GET"),
        ("/api/consent", "GET"),
        ("/api/consent", "POST"),
        ("/api/users/me", "GET"),
        ("/api/users/profile", "PUT"),
        ("/api/users/avatar", "POST"),
        ("/api/mcp/tokens", "GET"),
        ("/api/mcp/tokens", "POST"),
        ("/api/mcp/tokens/{token_id}", "DELETE"),
        ("/api/drafts", "GET"),
        ("/api/drafts", "POST"),
        ("/api/drafts/{draft_id}", "GET"),
        ("/api/drafts/{draft_id}", "PATCH"),
        ("/api/drafts/{draft_id}", "DELETE"),
        ("/api/drafts/{draft_id}/media", "GET"),
        ("/api/drafts/{draft_id}/media", "POST"),
        ("/api/drafts/{draft_id}/media", "PUT"),
        ("/api/drafts/{draft_id}/media/{media_id}", "DELETE"),
        ("/api/drafts/image", "POST"),
        ("/api/drafts/{draft_id}/image-url", "GET"),
        ("/api/events", "GET"),
        ("/api/events/batch", "POST"),
        ("/api/events/search", "POST"),
        ("/api/events/telemetry", "POST"),
        ("/api/events/telemetry/delete", "POST"),
        ("/api/events/{poster_id}", "GET"),
        ("/api/events/{poster_id}/like", "GET"),
        ("/api/events/{poster_id}/like", "POST"),
        ("/api/events/{poster_id}/like", "DELETE"),
        ("/api/seo/events/{event_slug}", "GET"),
        ("/api/posters/{poster_path:path}", "GET"),
        ("/health", "GET"),
    }

    missing = expected - routes
    assert not missing, f"Missing routes: {sorted(missing)}"
