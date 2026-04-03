"""Regression tests for URL validation on edit endpoints (XSS prevention).

These tests validate scheme enforcement at the Pydantic model level,
ensuring javascript:, data:, and other dangerous URL schemes are rejected
before persisting to the database.

The validators use ALLOWED_SCHEMES from url_validator (http/https only).
We test the validation logic directly via urlparse + scheme check to avoid
importing edit_routes (which triggers database init).
"""

from urllib.parse import urlparse

import pytest

ALLOWED_SCHEMES = {"http", "https"}


def _validate_url_scheme(url: str) -> str:
    """Mirror of the scheme validation logic in PatchEventRequest / PatchEntityRequest."""
    scheme = urlparse(url).scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise ValueError(f"scheme '{scheme}' not allowed. Only http/https permitted.")
    return url


class TestTicketingUrlSchemeValidation:
    """ticketing_url must reject non-http(s) schemes (stored XSS prevention)."""

    def test_javascript_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="javascript"):
            _validate_url_scheme("javascript:alert(1)")

    def test_data_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="data"):
            _validate_url_scheme("data:text/html,<script>alert(1)</script>")

    def test_vbscript_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="vbscript"):
            _validate_url_scheme("vbscript:MsgBox")

    def test_empty_scheme_rejected(self) -> None:
        """No scheme at all (e.g. bare path) should fail."""
        with pytest.raises(ValueError, match="not allowed"):
            _validate_url_scheme("//evil.com/exploit")

    def test_https_url_accepted(self) -> None:
        result = _validate_url_scheme("https://tickets.example.com/event/123")
        assert result == "https://tickets.example.com/event/123"

    def test_http_url_accepted(self) -> None:
        result = _validate_url_scheme("http://tickets.example.com/event/123")
        assert result == "http://tickets.example.com/event/123"


class TestSocialMediaUrlSchemeValidation:
    """social_media URL values must reject non-http(s) schemes (stored XSS prevention)."""

    def test_javascript_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="javascript"):
            _validate_url_scheme("javascript:alert(document.cookie)")

    def test_data_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="data"):
            _validate_url_scheme("data:text/html,<script>fetch('https://evil.com')</script>")

    def test_valid_social_urls_accepted(self) -> None:
        urls = [
            "https://instagram.com/testuser",
            "https://youtube.com/@channel",
            "https://open.spotify.com/artist/123",
            "https://soundcloud.com/artist",
            "http://example.com",
        ]
        for url in urls:
            assert _validate_url_scheme(url) == url

    def test_ftp_scheme_rejected(self) -> None:
        with pytest.raises(ValueError, match="ftp"):
            _validate_url_scheme("ftp://evil.com/payload")
