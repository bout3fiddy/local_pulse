"""Tests for ingestion API dependencies - auth/authz separation."""

from local_pulse.ingestion.api.dependencies import authorize_upload


def test_authorize_upload_allows_any_authenticated_email() -> None:
    authorize_upload("user@example.com")
