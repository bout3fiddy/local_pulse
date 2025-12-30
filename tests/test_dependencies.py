"""Tests for ingestion API dependencies - auth/authz separation."""

import json
import os
from unittest.mock import MagicMock, patch

import pytest

from apps.ingestion.api.dependencies import (
    EmailWhitelistService,
    authorize_upload,
)


class TestEmailWhitelistService:
    """Tests for EmailWhitelistService."""

    def test_parse_json_array(self):
        service = EmailWhitelistService()
        result = service._parse_emails('["user@example.com", "admin@test.org"]')
        assert result == ["user@example.com", "admin@test.org"]

    def test_parse_comma_separated(self):
        service = EmailWhitelistService()
        result = service._parse_emails("user@example.com, admin@test.org")
        assert result == ["user@example.com", "admin@test.org"]

    def test_parse_with_brackets_no_quotes(self):
        service = EmailWhitelistService()
        result = service._parse_emails("[user@example.com, admin@test.org]")
        assert result == ["user@example.com", "admin@test.org"]

    def test_parse_normalizes_to_lowercase(self):
        service = EmailWhitelistService()
        result = service._parse_emails('["USER@Example.COM"]')
        assert result == ["user@example.com"]

    def test_parse_strips_whitespace(self):
        service = EmailWhitelistService()
        result = service._parse_emails('["  user@example.com  "]')
        assert result == ["user@example.com"]

    def test_parse_invalid_json_not_array(self):
        service = EmailWhitelistService()
        result = service._parse_emails('{"not": "an array"}')
        assert result == []

    def test_is_email_allowed_case_insensitive(self):
        service = EmailWhitelistService()
        service._cached_emails = ["user@example.com"]

        assert service.is_email_allowed("user@example.com") is True
        assert service.is_email_allowed("USER@EXAMPLE.COM") is True
        assert service.is_email_allowed("other@example.com") is False

    def test_clear_cache(self):
        service = EmailWhitelistService()
        service._cached_emails = ["cached@example.com"]

        service.clear_cache()
        assert service._cached_emails is None

    def test_get_allowed_emails_caches_result(self):
        service = EmailWhitelistService()
        service._cached_emails = ["cached@example.com"]

        result = service.get_allowed_emails()
        assert result == ["cached@example.com"]

    def test_load_from_env_var(self):
        with patch.dict(os.environ, {"UPLOAD_ALLOWED_EMAILS": '["env@example.com"]'}):
            service = EmailWhitelistService()
            result = service._load_emails()
            assert result == ["env@example.com"]


class TestAuthorizeUpload:
    """Tests for authorize_upload function."""

    def test_local_mode_bypasses_whitelist(self):
        with patch.dict(os.environ, {"LOCAL_MODE": "true"}):
            authorize_upload("any@example.com")

    def test_raises_403_when_no_whitelist_configured(self):
        mock_service = MagicMock()
        mock_service.get_allowed_emails.return_value = []

        with patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False):
            from fastapi import HTTPException
            with pytest.raises(HTTPException) as exc_info:
                authorize_upload("user@example.com", whitelist_service=mock_service)

            assert exc_info.value.status_code == 403
            assert "not configured" in exc_info.value.detail

    def test_raises_403_when_email_not_in_whitelist(self):
        mock_service = MagicMock()
        mock_service.get_allowed_emails.return_value = ["allowed@example.com"]

        with patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False):
            from fastapi import HTTPException
            with pytest.raises(HTTPException) as exc_info:
                authorize_upload("notallowed@example.com", whitelist_service=mock_service)

            assert exc_info.value.status_code == 403
            assert "not authorized" in exc_info.value.detail

    def test_passes_when_email_in_whitelist(self):
        mock_service = MagicMock()
        mock_service.get_allowed_emails.return_value = ["allowed@example.com"]

        with patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False):
            authorize_upload("allowed@example.com", whitelist_service=mock_service)
