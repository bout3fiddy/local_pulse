"""
Tests for UploadRequest validation in the Ingestion API.

Purpose:
    Tests the request validation for the upload endpoint, including:
    - URL validation with SSRF protection
    - Field length limits
    - List validation for user_provided_urls
"""

import pytest
from pydantic import ValidationError

from local_pulse.ingestion.api.requests import UploadRequest
from local_pulse.shared import url_validator
from local_pulse.shared.entity_limits import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)


@pytest.fixture(autouse=True)
def _stub_public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_resolve(hostname: str) -> list[str]:
        if hostname.lower() == "localhost":
            return ["127.0.0.1"]
        return ["93.184.216.34"]

    monkeypatch.setattr(url_validator, "_resolve_hostname", _fake_resolve)


class TestUploadRequestValidFields:
    """Tests for valid UploadRequest field combinations."""

    def test_upload_request_valid_all_fields(self) -> None:
        """All fields populated with valid values should pass validation."""
        request = UploadRequest(
            user_provided_urls=["https://example.com/event"],
            location_hint="Amsterdam",
            extra_context="Dance music event at the club",
            ticketing_url="https://example.com/buy",
        )
        assert request.user_provided_urls == ["https://example.com/event"]
        assert request.location_hint == "Amsterdam"
        assert request.extra_context == "Dance music event at the club"
        assert request.ticketing_url == "https://example.com/buy"

    def test_upload_request_empty_fields(self) -> None:
        """All fields None should be valid (all fields are optional)."""
        request = UploadRequest()
        assert request.user_provided_urls is None
        assert request.location_hint is None
        assert request.extra_context is None
        assert request.ticketing_url is None

    def test_upload_request_partial_fields(self) -> None:
        """Some fields populated, others None should be valid."""
        request = UploadRequest(
            location_hint="Rotterdam",
            extra_context="Electronic music festival",
        )
        assert request.user_provided_urls is None
        assert request.location_hint == "Rotterdam"
        assert request.extra_context == "Electronic music festival"
        assert request.ticketing_url is None


class TestUploadRequestUrlValidation:
    """Tests for URL validation including SSRF protection."""

    def test_upload_request_url_too_long(self) -> None:
        """URL > 2000 characters should be rejected."""
        long_url = "https://example.com/" + "a" * 2000
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(user_provided_urls=[long_url])
        assert "2000 characters or less" in str(exc_info.value)

    def test_upload_request_ticketing_url_too_long(self) -> None:
        """Ticketing URL > 2000 characters should be rejected."""
        long_url = "https://tickets.example.com/" + "a" * 2000
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(ticketing_url=long_url)
        assert "2000 characters or less" in str(exc_info.value)

    def test_upload_request_urls_list_validation(self) -> None:
        """List of URLs should all be validated."""
        urls = [
            "https://example.com/event1",
            "https://example.com/event2",
            "https://example.com/event3",
        ]
        request = UploadRequest(user_provided_urls=urls)
        assert request.user_provided_urls is not None
        assert request.user_provided_urls == urls
        assert all(url.startswith("https://") for url in request.user_provided_urls)

    def test_upload_request_urls_list_filters_empty_strings(self) -> None:
        """Empty strings in URL list should be filtered out."""
        request = UploadRequest(
            user_provided_urls=["https://example.com/event", "", "  ", "https://example.org/"]
        )
        # Empty strings and whitespace-only strings are filtered
        assert request.user_provided_urls is not None
        assert request.user_provided_urls == ["https://example.com/event", "https://example.org/"]

    def test_upload_request_urls_list_all_empty_returns_none(self) -> None:
        """URL list with only empty strings should return None."""
        request = UploadRequest(user_provided_urls=["", "  ", ""])
        assert request.user_provided_urls is None

    def test_upload_request_ssrf_private_ip(self) -> None:
        """Private IP URLs should be rejected (SSRF protection)."""
        private_ips = [
            "http://192.168.1.1/",
            "http://10.0.0.1/admin",
            "http://172.16.0.1/internal",
        ]
        for ip_url in private_ips:
            with pytest.raises(ValidationError) as exc_info:
                UploadRequest(user_provided_urls=[ip_url])
            error_str = str(exc_info.value).lower()
            assert any(msg in error_str for msg in ["restricted ip", "not allowed", "blocked"])

    def test_upload_request_ssrf_localhost(self) -> None:
        """Localhost URLs should be rejected (SSRF protection)."""
        localhost_urls = [
            "http://localhost/admin",
            "http://127.0.0.1/",
            "http://127.0.0.254/secret",
        ]
        for url in localhost_urls:
            with pytest.raises(ValidationError) as exc_info:
                UploadRequest(user_provided_urls=[url])
            assert (
                "restricted" in str(exc_info.value).lower()
                or "not allowed" in str(exc_info.value).lower()
            )

    def test_upload_request_ssrf_metadata_endpoint(self) -> None:
        """Cloud metadata endpoint URLs should be rejected (SSRF protection)."""
        metadata_urls = [
            "http://169.254.169.254/latest/meta-data/",  # AWS metadata
            "http://metadata.google.internal/computeMetadata/v1/",  # GCP metadata
        ]
        for url in metadata_urls:
            with pytest.raises(ValidationError) as exc_info:
                UploadRequest(user_provided_urls=[url])
            # Check for any of the expected error messages
            error_str = str(exc_info.value).lower()
            assert any(
                msg in error_str
                for msg in ["restricted", "not allowed", "blocked", "hostname is not allowed"]
            )

    def test_upload_request_non_http_scheme(self) -> None:
        """Non-HTTP(S) schemes should be rejected."""
        non_http_urls = [
            "ftp://example.com/file",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
        ]
        for url in non_http_urls:
            with pytest.raises(ValidationError) as exc_info:
                UploadRequest(user_provided_urls=[url])
            assert (
                "not allowed" in str(exc_info.value).lower()
                or "only http/https" in str(exc_info.value).lower()
            )

    def test_upload_request_ticketing_url_ssrf_private_ip(self) -> None:
        """Ticketing URL with private IP should be rejected."""
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(ticketing_url="http://192.168.1.1/tickets")
        assert (
            "restricted" in str(exc_info.value).lower()
            or "not allowed" in str(exc_info.value).lower()
        )


class TestUploadRequestFieldLengthLimits:
    """Tests for field length validation."""

    def test_upload_request_location_hint_too_long(self) -> None:
        """Location hint > 255 characters should be rejected."""
        long_hint = "A" * 256
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(location_hint=long_hint)
        assert "255 characters or less" in str(exc_info.value)

    def test_upload_request_location_hint_at_limit(self) -> None:
        """Location hint exactly at 255 characters should be valid."""
        hint_at_limit = "A" * 255
        request = UploadRequest(location_hint=hint_at_limit)
        assert request.location_hint is not None
        assert len(request.location_hint) == MAX_LOCATION_HINT_LENGTH

    def test_upload_request_extra_context_too_long(self) -> None:
        """Extra context > MAX_EXTRA_CONTEXT_LENGTH characters should be rejected."""
        long_context = "B" * (MAX_EXTRA_CONTEXT_LENGTH + 1)
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(extra_context=long_context)
        assert f"{MAX_EXTRA_CONTEXT_LENGTH} characters or less" in str(exc_info.value)

    def test_upload_request_extra_context_at_limit(self) -> None:
        """Extra context exactly at MAX_EXTRA_CONTEXT_LENGTH characters should be valid."""
        context_at_limit = "B" * MAX_EXTRA_CONTEXT_LENGTH
        request = UploadRequest(extra_context=context_at_limit)
        assert request.extra_context is not None
        assert len(request.extra_context) == MAX_EXTRA_CONTEXT_LENGTH

    def test_upload_request_url_at_limit(self) -> None:
        """URL exactly at 2000 characters should be valid."""
        # Build a URL that's exactly 2000 chars
        base = "https://example.com/"
        padding = "a" * (MAX_URL_LENGTH - len(base))
        url_at_limit = base + padding
        assert len(url_at_limit) == MAX_URL_LENGTH
        request = UploadRequest(user_provided_urls=[url_at_limit])
        assert request.user_provided_urls is not None
        assert request.user_provided_urls[0] == url_at_limit

    def test_upload_request_venue_place_id_too_long(self) -> None:
        """Venue place ID > 255 characters should be rejected."""
        long_place_id = "p" * 256
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(venue_place_id=long_place_id)
        assert "255 characters or less" in str(exc_info.value)

    def test_upload_request_venue_place_id_at_limit(self) -> None:
        """Venue place ID exactly at 255 characters should be valid."""
        place_id_at_limit = "p" * 255
        request = UploadRequest(venue_place_id=place_id_at_limit)
        assert request.venue_place_id == place_id_at_limit


class TestUploadRequestDatetimeValidation:
    """Tests for event_datetime ISO boundary validation."""

    def test_upload_request_event_datetime_valid_iso(self) -> None:
        request = UploadRequest(event_datetime="2026-03-01T20:00:00Z")
        assert request.event_datetime == "2026-03-01T20:00:00Z"

    def test_upload_request_event_datetime_blank_normalizes_to_none(self) -> None:
        request = UploadRequest(event_datetime="   ")
        assert request.event_datetime is None

    def test_upload_request_event_datetime_invalid_raises(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            UploadRequest(event_datetime="not-a-datetime")
        assert "event_datetime must be an ISO-8601 datetime" in str(exc_info.value)
