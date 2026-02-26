"""Tests for shared boundary validator primitives."""

from __future__ import annotations

import pytest

from local_pulse.shared import url_validator
from local_pulse.shared.boundary_validators import (
    BoundaryValidationError,
    parse_iso_datetime,
    validate_http_url,
    validate_iso_datetime_string,
)


@pytest.fixture(autouse=True)
def _stub_public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_resolve(hostname: str) -> list[str]:
        if hostname.lower() == "localhost":
            return ["127.0.0.1"]
        return ["93.184.216.34"]

    monkeypatch.setattr(url_validator, "_resolve_hostname", _fake_resolve)


def test_validate_http_url_accepts_https() -> None:
    assert validate_http_url(" https://example.com/path ") == "https://example.com/path"


def test_validate_http_url_rejects_private_ip() -> None:
    with pytest.raises(BoundaryValidationError):
        validate_http_url("http://192.168.1.1/private")


def test_parse_iso_datetime_supports_z_suffix() -> None:
    parsed = parse_iso_datetime("2026-03-01T20:00:00Z")
    assert parsed.year == 2026
    assert parsed.hour == 20


def test_validate_iso_datetime_string_returns_trimmed_value() -> None:
    assert (
        validate_iso_datetime_string(" 2026-03-01T20:00:00+00:00 ")
        == "2026-03-01T20:00:00+00:00"
    )


def test_parse_iso_datetime_rejects_invalid_value() -> None:
    with pytest.raises(BoundaryValidationError):
        parse_iso_datetime("not-a-datetime")
