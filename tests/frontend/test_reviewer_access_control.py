"""Regression tests for reviewer access control (allowlist enforcement)."""

import pytest
from fastapi import HTTPException

from local_pulse.shared.email_allowlist import require_allowed_email


class TestReviewerAllowlist:
    """require_allowed_email must enforce the reviewer allowlist."""

    def test_unconfigured_returns_503(self) -> None:
        """No allowlist configured → fail-closed 503."""
        with pytest.raises(HTTPException) as exc_info:
            require_allowed_email("user@example.com", raw_allowlist=None)
        assert exc_info.value.status_code == 503

    def test_empty_string_returns_503(self) -> None:
        with pytest.raises(HTTPException) as exc_info:
            require_allowed_email("user@example.com", raw_allowlist="")
        assert exc_info.value.status_code == 503

    def test_wildcard_allows_any(self) -> None:
        result = require_allowed_email("anyone@example.com", raw_allowlist="*")
        assert result == "anyone@example.com"

    def test_listed_email_allowed(self) -> None:
        result = require_allowed_email(
            "reviewer@example.com",
            raw_allowlist="reviewer@example.com,other@example.com",
        )
        assert result == "reviewer@example.com"

    def test_unlisted_email_rejected(self) -> None:
        with pytest.raises(HTTPException) as exc_info:
            require_allowed_email(
                "intruder@example.com",
                raw_allowlist="reviewer@example.com",
            )
        assert exc_info.value.status_code == 403

    def test_case_insensitive(self) -> None:
        result = require_allowed_email(
            "Reviewer@Example.COM",
            raw_allowlist="reviewer@example.com",
        )
        assert result == "reviewer@example.com"
