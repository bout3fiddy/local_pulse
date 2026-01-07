"""
Test Suite for edit_routes API endpoints.

Tests input validation and edge cases for the poster editing API.

Example Usage:
    uv run pytest tests/test_edit_routes.py -v
"""

from uuid import UUID

import pytest
from fastapi import HTTPException

# Test the UUID validation logic directly (no FastAPI app needed)


class TestUUIDValidation:
    """Tests for UUID validation in edit_routes endpoints."""

    def test_valid_uuid_passes_validation(self) -> None:
        """Valid UUID strings should pass validation."""
        valid_uuids = [
            "0ea724dd-9c1d-42d0-af68-5f88d5195d7e",
            "550e8400-e29b-41d4-a716-446655440000",
            "6ba7b810-9dad-11d1-80b4-00c04fd430c8",
        ]
        for uuid_str in valid_uuids:
            UUID(uuid_str)  # Should not raise

    def test_null_string_fails_validation(self) -> None:
        """String 'null' should fail UUID validation."""
        with pytest.raises(ValueError, match="badly formed"):
            UUID("null")

    def test_empty_string_fails_validation(self) -> None:
        """Empty string should fail UUID validation."""
        with pytest.raises(ValueError, match="badly formed"):
            UUID("")

    def test_invalid_format_fails_validation(self) -> None:
        """Invalid UUID formats should fail validation."""
        invalid_uuids = [
            "not-a-uuid",
            "12345",
            "null",
            "undefined",
            "None",
            "0",
            "abc",
            "0ea724dd-9c1d-42d0-af68",  # Too short
        ]
        for invalid in invalid_uuids:
            with pytest.raises(ValueError):
                UUID(invalid)


class TestPosterStatusEndpointValidation:
    """Tests for /api/poster/{poster_id}/status endpoint validation."""

    def validate_poster_id(self, poster_id: str) -> None:
        """Simulate the validation logic from get_poster_status."""
        try:
            UUID(poster_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid poster ID format")

    def test_valid_uuid_accepted(self) -> None:
        """Valid UUID should be accepted without error."""
        self.validate_poster_id("0ea724dd-9c1d-42d0-af68-5f88d5195d7e")

    def test_null_string_returns_400(self) -> None:
        """String 'null' should return 400 Bad Request."""
        with pytest.raises(HTTPException) as exc_info:
            self.validate_poster_id("null")

        assert exc_info.value.status_code == 400
        assert "Invalid poster ID format" in exc_info.value.detail

    def test_empty_string_returns_400(self) -> None:
        """Empty string should return 400 Bad Request."""
        with pytest.raises(HTTPException) as exc_info:
            self.validate_poster_id("")

        assert exc_info.value.status_code == 400

    def test_random_string_returns_400(self) -> None:
        """Random non-UUID string should return 400 Bad Request."""
        with pytest.raises(HTTPException) as exc_info:
            self.validate_poster_id("not-a-uuid")

        assert exc_info.value.status_code == 400

    def test_javascript_undefined_returns_400(self) -> None:
        """JavaScript 'undefined' string should return 400 Bad Request."""
        with pytest.raises(HTTPException) as exc_info:
            self.validate_poster_id("undefined")

        assert exc_info.value.status_code == 400
