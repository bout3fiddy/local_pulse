"""Tests for frontend SEO route rendering helpers."""


import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from starlette.requests import Request

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime.api.route_constants import SEO_CACHE_CONTROL
from local_pulse.public_runtime.api.seo_routes import _render_event_detail_response
from local_pulse.public_runtime.api.seo_routes import _render_event_page_html
from local_pulse.public_runtime.api.seo_routes import render_frontend_index_with_head_snippet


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


@pytest.mark.asyncio
async def test_render_event_detail_response_redirects_non_canonical_city_path() -> None:
    request = _build_request("/events/utrecht/e/test-event--1234/")
    fake_event_detail = SimpleNamespace()

    with (
        patch(
            "local_pulse.public_runtime.api.seo_routes._load_event_detail",
            new=AsyncMock(return_value=fake_event_detail),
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
    fake_event_detail = SimpleNamespace()
    expected_html = "<html><body>ok</body></html>"

    with (
        patch(
            "local_pulse.public_runtime.api.seo_routes._load_event_detail",
            new=AsyncMock(return_value=fake_event_detail),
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

    render_page_mock.assert_called_once_with({"canonical_path": "/events/netherlands/e/test-event--1234/"})
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == SEO_CACHE_CONTROL
    assert response.body.decode("utf-8") == expected_html
