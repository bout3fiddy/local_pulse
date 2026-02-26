"""Tests for shared Google auth header helpers."""

from local_pulse.shared.gcp_auth import build_auth_headers, build_authorization_header


def test_build_authorization_header_bearer() -> None:
    assert build_authorization_header("token-123") == {"Authorization": "Bearer token-123"}


def test_build_authorization_header_custom_scheme() -> None:
    assert build_authorization_header("token-123", scheme="OAuth") == {
        "Authorization": "OAuth token-123"
    }


def test_build_authorization_header_empty_token_returns_empty() -> None:
    assert build_authorization_header("   ") == {}


def test_build_auth_headers_includes_quota_project_when_set() -> None:
    headers = build_auth_headers("token-123", quota_project="project-abc")
    assert headers["Authorization"] == "Bearer token-123"
    assert headers["Content-Type"] == "application/json"
    assert headers["X-Goog-User-Project"] == "project-abc"
