"""Tests for frontend SEO route rendering helpers."""

from __future__ import annotations

from types import SimpleNamespace

from apps.frontend.api.seo_routes import _render_event_page_html


def test_render_event_page_html_escapes_json_ld_script_breakout() -> None:
    event_detail = SimpleNamespace(poster=SimpleNamespace(poster_text="Poster body"))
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

    html_doc = _render_event_page_html(event_detail, metadata)

    assert '<script type="application/ld+json">' in html_doc
    assert "</script><script>alert(1)</script>" not in html_doc
    assert "\\u003c/script\\u003e\\u003cscript\\u003ealert(1)\\u003c/script\\u003e" in html_doc
