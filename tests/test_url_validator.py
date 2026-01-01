"""Tests for SSRF-safe URL validation."""

import pytest

from apps.shared.url_validator import URLValidationError, validate_url_safe


def test_validate_url_safe_blocks_encoded_private_ip(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.shared import url_validator

    monkeypatch.setattr(url_validator, "ALLOW_LOCAL_URLS", False)
    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["127.0.0.1"])

    with pytest.raises(URLValidationError, match="restricted IP"):
        validate_url_safe("http://%31%32%37.0.0.1")


def test_validate_url_safe_blocks_metadata_hostname() -> None:
    with pytest.raises(URLValidationError, match="hostname is not allowed"):
        validate_url_safe("http://metadata.google.internal")


def test_validate_url_safe_allows_public_https(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.shared import url_validator

    monkeypatch.setattr(url_validator, "_resolve_hostname", lambda _hostname: ["93.184.216.34"])

    assert validate_url_safe("https://example.com") == "https://example.com"
