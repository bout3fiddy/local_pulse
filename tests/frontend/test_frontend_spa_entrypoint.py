"""Tests for serving the frontend SPA entrypoint."""


import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from local_pulse.public_runtime.api import route_constants


def build_frontend_client(
    monkeypatch: pytest.MonkeyPatch,
    dist_dir: Path,
    *,
    site_url: str = "https://staging.localpulse.nl",
) -> TestClient:
    """Create a TestClient for the frontend app with a custom dist directory."""
    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist_dir))
    monkeypatch.setenv("VISUAL_TEST_MODE", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("SITE_URL", site_url)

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
        "local_pulse.public_runtime.main",
    ]
    for module_name in modules_to_reload:
        if module_name in sys.modules:
            monkeypatch.delitem(sys.modules, module_name)

    frontend_main = importlib.import_module("local_pulse.public_runtime.main")
    return TestClient(frontend_main.app)


def test_frontend_root_serves_index(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Root path should serve the SPA index.html."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text(
        (
            "<html><head><title>Local Pulse</title>"
            '<meta property="og:title" content="Local Pulse — Discover Local Events" />'
            '<meta property="og:url" content="https://localpulse.nl/" />'
            '<meta name="twitter:card" content="summary" />'
            "</head><body>Local Pulse</body></html>"
        ),
        encoding="utf-8",
    )
    (dist_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")

    client = build_frontend_client(
        monkeypatch,
        dist_dir,
        site_url="https://staging.localpulse.nl",
    )

    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert response.headers.get("Cache-Control") == route_constants.HTML_CACHE_CONTROL
    assert '<link rel="canonical" href="https://staging.localpulse.nl/" />' in response.text
    assert '<meta property="og:url" content="https://staging.localpulse.nl/" />' in response.text
    assert 'content="https://localpulse.nl/"' not in response.text
    assert '"url": "https://staging.localpulse.nl/"' in response.text
    assert '"target": "https://staging.localpulse.nl/?q={search_term_string}"' in response.text
    assert '"@type": "WebSite"' in response.text


def test_frontend_noindex_pages_strip_homepage_social_metadata(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Noindex legal pages should not keep homepage OG/Twitter metadata."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text(
        (
            "<html><head>"
            '<meta property="og:title" content="Local Pulse" />'
            '<meta property="og:url" content="https://localpulse.nl/" />'
            '<meta name="twitter:title" content="Local Pulse" />'
            '<link rel="canonical" href="https://localpulse.nl/" />'
            '<script type="application/ld+json">{"@type":"WebSite"}</script>'
            "</head><body>Local Pulse</body></html>"
        ),
        encoding="utf-8",
    )
    (dist_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")

    client = build_frontend_client(monkeypatch, dist_dir)
    response = client.get("/privacy")

    assert response.status_code == 200
    assert '<meta name="robots" content="noindex, nofollow" />' in response.text
    assert '<meta property="og:title" content="Local Pulse" />' not in response.text
    assert '<meta property="og:url" content="https://localpulse.nl/" />' not in response.text
    assert '<meta name="twitter:title" content="Local Pulse" />' not in response.text
    assert 'rel="canonical"' not in response.text
    assert '"@type":"WebSite"' not in response.text


def test_build_homepage_head_snippet_escapes_runtime_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
    (dist_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")

    build_frontend_client(monkeypatch, dist_dir)
    frontend_main = importlib.import_module("local_pulse.public_runtime.main")

    monkeypatch.setattr(
        frontend_main.settings,
        "site_url",
        "https://staging.localpulse.nl/</script>?x=1&y=2",
    )

    snippet = frontend_main._build_homepage_head_snippet()

    assert (
        '<link rel="canonical" '
        'href="https://staging.localpulse.nl/&lt;/script&gt;?x=1&amp;y=2/" />'
    ) in snippet
    assert (
        '<meta property="og:url" '
        'content="https://staging.localpulse.nl/&lt;/script&gt;?x=1&amp;y=2/" />'
    ) in snippet
    assert "\\u003c/script\\u003e?x=1\\u0026y=2/" in snippet


def test_frontend_spa_fallback_sets_no_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Client-side routes should return index.html with no-store cache control."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html>Local Pulse</html>", encoding="utf-8")
    (dist_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")

    client = build_frontend_client(monkeypatch, dist_dir)
    response = client.get("/some-client-route")

    assert response.status_code == 200
    assert response.headers.get("Cache-Control") == route_constants.HTML_CACHE_CONTROL


def test_frontend_service_worker_cache_control(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Service worker should be served with no-cache headers."""
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<html>Local Pulse</html>", encoding="utf-8")
    (dist_dir / "sw.js").write_text("self.addEventListener('fetch', () => {});", encoding="utf-8")

    client = build_frontend_client(monkeypatch, dist_dir)
    response = client.get("/sw.js")

    assert response.status_code == 200
    assert response.headers.get("Cache-Control") == route_constants.SERVICE_WORKER_CACHE_CONTROL


def test_repo_index_uses_summary_twitter_card_without_image() -> None:
    """The baseline homepage metadata should not advertise a large-image card without an image."""
    repo_index = Path(__file__).resolve().parents[2] / "services/public-runtime/index.html"
    html = repo_index.read_text(encoding="utf-8")

    assert '<meta name="twitter:card" content="summary" />' in html
    assert '<meta name="twitter:card" content="summary_large_image" />' not in html
