"""Tests for ingestion API dependencies - auth/authz separation."""

import pytest
from fastapi import HTTPException

from local_pulse.ingestion.api.auth import authorize_upload


def test_authorize_upload_requires_configured_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    from local_pulse.shared.settings import settings

    monkeypatch.setattr(settings, "upload_allowed_emails", None)

    with pytest.raises(HTTPException) as exc_info:
        authorize_upload("user@example.com")

    assert exc_info.value.status_code == 503
