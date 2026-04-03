"""Tests for frontend SEO route rendering helpers."""


import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from starlette.requests import Request

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.route_constants import SEO_CACHE_CONTROL
from local_pulse.public_runtime.utils.event_expiration import EXPIRED_EVENT_GRACE_DAYS
from local_pulse.public_runtime.api.seo_routes import (
    _is_event_expired,
    _render_event_detail_response,
    _render_event_page_html,
    render_frontend_index_with_head_snippet,
)


def _build_request(path: str) -> Request:
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": path,
            "raw_path": path.encode("utf-8"),
            "query_string": b"",
            "headers": [],
            "server": ("testserver", 443),
            "client": ("testclient", 12345),
            "root_path": "",
        }
    )


def test_render_event_page_html_escapes_json_ld_script_breakout() -> None:
    metadata = {
        "title": "Test Event",
        "description": "Test description",
        "canonical_url": "https://example.com/events/e/test-event--poster/",
        "image_url": None,
        "image_alt": "Poster",
        "event_datetime_iso": None,
        "event_datetime_display": None,
        "venue_name": None,
        "venue_address": None,
        "ticket_url": None,
        "json_ld": '{"name":"x</script><script>alert(1)</script>"}',
        "performers": [],
    }

    shell_html = (
        "<!doctype html>"
        "<html><head><meta name=\"description\" content=\"Local Pulse\" /><title>Local Pulse</title>"
        "</head><body><div id=\"root\"></div></body></html>"
    )
    with patch(
        "local_pulse.public_runtime.api.seo_routes._load_frontend_index_html",
        return_value=shell_html,
    ):
        html_doc = _render_event_page_html(metadata)

    assert '<script type="application/ld+json">' in html_doc
    assert "</script><script>alert(1)</script>" not in html_doc
    assert "\\u003c/script\\u003e\\u003cscript\\u003ealert(1)\\u003c/script\\u003e" in html_doc
    assert "<div id=\"root\"></div>" in html_doc
    assert "<title>Test Event | Local Pulse</title>" in html_doc


def test_render_event_page_html_replaces_baseline_tags_and_restores_site_name() -> None:
    metadata = {
        "title": "Test Event",
        "description": "Test description",
        "canonical_url": "https://example.com/events/e/test-event--poster/",
        "image_url": None,
        "image_alt": "Poster",
        "event_datetime_iso": None,
        "event_datetime_display": None,
        "venue_name": None,
        "venue_address": None,
        "ticket_url": None,
        "json_ld": None,
        "performers": [],
    }

    shell_html = (
        "<!doctype html><html><head>"
        "<meta property=\"og:type\" content=\"website\" />"
        "<meta property=\"og:site_name\" content=\"Local Pulse\" />"
        "<meta property=\"og:title\" content=\"Local Pulse — Discover Local Events\" />"
        "<meta name=\"twitter:title\" content=\"Local Pulse — Discover Local Events\" />"
        "<link rel=\"canonical\" href=\"https://localpulse.nl/\" />"
        "<script type=\"application/ld+json\">{\"@type\":\"WebSite\"}</script>"
        "<meta name=\"description\" content=\"Local Pulse\" />"
        "<title>Local Pulse</title>"
        "</head><body><div id=\"root\"></div></body></html>"
    )
    with patch(
        "local_pulse.public_runtime.api.seo_routes._load_frontend_index_html",
        return_value=shell_html,
    ):
        html_doc = _render_event_page_html(metadata)

    assert html_doc.count('<meta property="og:site_name" content="Local Pulse" />') == 1
    assert '<meta property="og:type" content="website" />' not in html_doc
    assert '<link rel="canonical" href="https://localpulse.nl/" />' not in html_doc
    assert '<script type="application/ld+json">{"@type":"WebSite"}</script>' not in html_doc
    assert (
        '<meta property="og:title" content="Local Pulse — Discover Local Events" />' not in html_doc
    )


def test_render_event_page_html_emits_og_image_dimensions() -> None:
    """Regression: og:image:width/height are required for social-media previews."""
    metadata = {
        "title": "Test Event",
        "description": "Test description",
        "canonical_url": "https://example.com/events/e/test-event--poster/",
        "image_url": "https://cdn.test/poster.jpg",
        "image_width": 1024,
        "image_height": 683,
        "image_alt": "Event poster",
        "event_datetime_iso": None,
        "event_datetime_display": None,
        "venue_name": None,
        "venue_address": None,
        "ticket_url": None,
        "json_ld": None,
        "performers": [],
    }
    shell_html = (
        "<!doctype html><html><head>"
        '<meta name="description" content="Local Pulse" />'
        "<title>Local Pulse</title>"
        "</head><body></body></html>"
    )
    with patch(
        "local_pulse.public_runtime.api.seo_routes._load_frontend_index_html",
        return_value=shell_html,
    ):
        html_doc = _render_event_page_html(metadata)

    assert '<meta property="og:image" content="https://cdn.test/poster.jpg" />' in html_doc
    assert '<meta property="og:image:width" content="1024" />' in html_doc
    assert '<meta property="og:image:height" content="683" />' in html_doc
    assert '<meta name="twitter:card" content="summary_large_image" />' in html_doc


def test_render_event_page_html_places_og_tags_at_baseline_comment() -> None:
    """OG tags should be injected early in <head>, where the baseline comment was."""
    metadata = {
        "title": "Test Event",
        "description": "A test",
        "canonical_url": "https://example.com/events/e/test/",
        "image_url": "https://cdn.test/poster.jpg",
        "image_width": None,
        "image_height": None,
        "image_alt": "Event poster",
        "event_datetime_iso": None,
        "event_datetime_display": None,
        "venue_name": None,
        "venue_address": None,
        "ticket_url": None,
        "json_ld": None,
        "performers": [],
    }
    shell_html = (
        "<!doctype html><html><head>"
        '<meta name="description" content="Local Pulse" />'
        "<title>Local Pulse</title>"
        "<!-- Baseline OG / Twitter tags (overridden by server-rendered event pages) -->"
        '<script type="module" src="/assets/main.js"></script>'
        "<style>body{margin:0}</style>"
        "</head><body></body></html>"
    )
    with patch(
        "local_pulse.public_runtime.api.seo_routes._load_frontend_index_html",
        return_value=shell_html,
    ):
        html_doc = _render_event_page_html(metadata)

    # OG tags must appear before the script/style blocks.
    og_pos = html_doc.index('<meta property="og:type"')
    script_pos = html_doc.index("<script")
    assert og_pos < script_pos, "OG tags should be placed before JS/CSS in <head>"


def test_render_event_page_html_json_ld_with_unicode_escapes_does_not_crash() -> None:
    """JSON-LD containing \\u escape sequences must not crash re.sub replacement.

    Regression: the snippet passed as a replacement string to re.sub contained
    \\u003c from JSON-LD escaping, which Python 3.14 treated as an invalid
    regex backreference (re.PatternError: bad escape \\u).
    """
    json_ld = (
        '{"@context":"https://schema.org","@type":"Event",'
        '"name":"Rock & Roll <Party>","url":"https://example.com/events/e/test/"}'
    )
    metadata = {
        "title": "Rock & Roll <Party>",
        "description": "A test event",
        "canonical_url": "https://example.com/events/e/test/",
        "image_url": "https://cdn.test/poster.jpg",
        "image_width": 800,
        "image_height": 1200,
        "image_alt": "Event poster",
        "event_datetime_iso": None,
        "event_datetime_display": None,
        "venue_name": None,
        "venue_address": None,
        "ticket_url": None,
        "json_ld": json_ld,
        "performers": [],
    }
    shell_html = (
        "<!doctype html><html><head>"
        "<!-- Baseline OG / Twitter tags (overridden by server-rendered event pages) -->"
        '<meta property="og:type" content="website" />'
        "</head><body></body></html>"
    )
    with patch(
        "local_pulse.public_runtime.api.seo_routes._load_frontend_index_html",
        return_value=shell_html,
    ):
        html_doc = _render_event_page_html(metadata)

    # The escaped JSON-LD must appear in the output without crashing.
    assert "\\u003c" in html_doc, "JSON-LD < should be escaped as \\u003c"
    assert "\\u003e" in html_doc, "JSON-LD > should be escaped as \\u003e"
    assert "\\u0026" in html_doc, "JSON-LD & should be escaped as \\u0026"


def test_render_frontend_index_with_head_snippet_injects_content_before_head_close(
    tmp_path: Path,
) -> None:
    index_path = tmp_path / "index.html"
    index_path.write_text(
        "<!doctype html><html><head><title>Local Pulse</title></head><body></body></html>",
        encoding="utf-8",
    )

    html_doc = render_frontend_index_with_head_snippet(
        index_path,
        '<meta name="robots" content="index,follow" />',
    )

    assert '<meta name="robots" content="index,follow" />' in html_doc
    assert (
        html_doc.index('<meta name="robots" content="index,follow" />')
        < html_doc.index("</head>")
    )


def test_render_frontend_index_with_head_snippet_can_strip_baseline_tags(tmp_path: Path) -> None:
    index_path = tmp_path / "index.html"
    index_path.write_text(
        (
            "<!doctype html><html><head>"
            '<meta property="og:title" content="Local Pulse" />'
            '<meta name="twitter:title" content="Local Pulse" />'
            '<link rel="canonical" href="https://localpulse.nl/" />'
            "</head><body></body></html>"
        ),
        encoding="utf-8",
    )

    html_doc = render_frontend_index_with_head_snippet(
        index_path,
        '<meta name="robots" content="noindex, nofollow" />',
        strip_baseline_seo=True,
    )

    assert '<meta name="robots" content="noindex, nofollow" />' in html_doc
    assert '<meta property="og:title" content="Local Pulse" />' not in html_doc
    assert '<meta name="twitter:title" content="Local Pulse" />' not in html_doc
    assert '<link rel="canonical" href="https://localpulse.nl/" />' not in html_doc


def _fake_event_detail(
    event_datetime: datetime | None = None,
    event_datetimes: list[datetime] | None = None,
) -> SimpleNamespace:
    """Build a minimal fake event detail with the required event date fields."""
    if event_datetime is None and event_datetimes is None:
        # Default to a future date so event is not expired
        event_datetime = datetime.now(timezone.utc) + timedelta(days=30)
    return SimpleNamespace(
        event=SimpleNamespace(
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
        )
    )


@pytest.mark.asyncio
async def test_render_event_detail_response_redirects_non_canonical_city_path() -> None:
    request = _build_request("/events/utrecht/e/test-event--1234/")
    fake_detail = _fake_event_detail()

    with (
        patch(
            "local_pulse.public_runtime.api.seo_routes._load_event_detail",
            new=AsyncMock(return_value=fake_detail),
        ),
        patch(
            "local_pulse.public_runtime.api.seo_routes.build_event_page_metadata",
            return_value={"canonical_path": "/events/netherlands/e/test-event--1234/"},
        ),
    ):
        response = await _render_event_detail_response(
            request,
            city_slug="utrecht",
            event_slug="test-event--1234",
        )

    assert response.status_code == 308
    assert response.headers["location"] == "/events/netherlands/e/test-event--1234/"


@pytest.mark.asyncio
async def test_render_event_detail_response_renders_html_for_canonical_path() -> None:
    request = _build_request("/events/netherlands/e/test-event--1234/")
    fake_detail = _fake_event_detail()
    expected_html = "<html><body>ok</body></html>"

    with (
        patch(
            "local_pulse.public_runtime.api.seo_routes._load_event_detail",
            new=AsyncMock(return_value=fake_detail),
        ),
        patch(
            "local_pulse.public_runtime.api.seo_routes.build_event_page_metadata",
            return_value={"canonical_path": "/events/netherlands/e/test-event--1234/"},
        ),
        patch(
            "local_pulse.public_runtime.api.seo_routes._render_event_page_html",
            return_value=expected_html,
        ) as render_page_mock,
    ):
        response = await _render_event_detail_response(
            request,
            city_slug="netherlands",
            event_slug="test-event--1234",
        )

    render_page_mock.assert_called_once_with({"canonical_path": "/events/netherlands/e/test-event--1234/"}, noindex=False)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == SEO_CACHE_CONTROL
    assert response.body.decode("utf-8") == expected_html


# --- Expired event tests (MAK-265) ---


def test_is_event_expired_returns_true_for_old_event() -> None:
    old_dt = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)
    detail = _fake_event_detail(event_datetime=old_dt)
    assert _is_event_expired(detail) is True


def test_is_event_expired_returns_false_within_grace_period() -> None:
    recent_dt = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS - 1)
    detail = _fake_event_detail(event_datetime=recent_dt)
    assert _is_event_expired(detail) is False


def test_is_event_expired_returns_false_for_future_event() -> None:
    future_dt = datetime.now(timezone.utc) + timedelta(days=30)
    detail = _fake_event_detail(event_datetime=future_dt)
    assert _is_event_expired(detail) is False


def test_is_event_expired_returns_false_when_no_datetime() -> None:
    detail = SimpleNamespace(event=SimpleNamespace(event_datetime=None, event_datetimes=None))
    assert _is_event_expired(detail) is False


def test_is_event_expired_handles_naive_datetime() -> None:
    old_dt = datetime.utcnow() - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)  # noqa: DTZ003
    detail = _fake_event_detail(event_datetime=old_dt)
    assert _is_event_expired(detail) is True


def test_is_event_expired_uses_latest_multi_day_datetime() -> None:
    old_start = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 10)
    recent_end = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS - 1)
    detail = _fake_event_detail(
        event_datetime=old_start,
        event_datetimes=[old_start, recent_end],
    )

    assert _is_event_expired(detail) is False


def test_is_event_expired_uses_event_datetimes_when_primary_datetime_missing() -> None:
    stale_end = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)
    detail = _fake_event_detail(event_datetime=None, event_datetimes=[stale_end])

    assert _is_event_expired(detail) is True


@pytest.mark.asyncio
async def test_render_event_detail_response_adds_noindex_for_expired_event() -> None:
    """Expired events remain viewable (200) but get noindex to prevent stale SEO indexing."""
    request = _build_request("/events/amsterdam/e/old-event--1234/")
    expired_dt = datetime.now(timezone.utc) - timedelta(days=EXPIRED_EVENT_GRACE_DAYS + 1)
    fake_detail = _fake_event_detail(event_datetime=expired_dt)
    expected_html = "<html><head></head><body>ok</body></html>"

    with (
        patch(
            "local_pulse.public_runtime.api.seo_routes._load_event_detail",
            new=AsyncMock(return_value=fake_detail),
        ),
        patch(
            "local_pulse.public_runtime.api.seo_routes.build_event_page_metadata",
            return_value={"canonical_path": "/events/amsterdam/e/old-event--1234/"},
        ),
        patch(
            "local_pulse.public_runtime.api.seo_routes._render_event_page_html",
            return_value=expected_html,
        ) as render_page_mock,
    ):
        response = await _render_event_detail_response(
            request,
            city_slug="amsterdam",
            event_slug="old-event--1234",
        )

    render_page_mock.assert_called_once_with(
        {"canonical_path": "/events/amsterdam/e/old-event--1234/"},
        noindex=True,
    )
    assert response.status_code == 200
