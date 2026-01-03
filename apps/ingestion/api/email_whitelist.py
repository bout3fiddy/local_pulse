"""
Email Whitelist Service

Purpose:
    Service for managing upload email whitelist.
    Loads allowed emails from environment variable or Secret Manager.

@summary: Email whitelist authorization for uploads
"""

import json
import logging

from apps.shared.settings import settings

logger = logging.getLogger(__name__)


class EmailWhitelistService:
    """
    Service for managing upload email whitelist.

    Loads allowed emails from environment variable or Secret Manager.
    Implements fail-secure: returns empty list on any error.
    """

    def __init__(self) -> None:
        self._cached_emails: list[str] | None = None

    def get_allowed_emails(self) -> list[str]:
        """
        Get list of allowed email addresses for upload access.

        SECURITY: Fail-secure behavior - returns empty list on any error,
        which causes authorization to deny all uploads.
        """
        if self._cached_emails is not None:
            return self._cached_emails

        self._cached_emails = self._load_emails()
        return self._cached_emails

    def _load_emails(self) -> list[str]:
        """Load emails from environment or Secret Manager."""
        emails_json = settings.upload_allowed_emails_raw

        if not emails_json:
            logger.warning("⚠️  UPLOAD_ALLOWED_EMAILS not configured - uploads disabled")
            return []

        return self._parse_emails(emails_json)

    def _parse_emails(self, emails_json: str) -> list[str]:
        """Parse emails from JSON array or comma-separated string."""
        try:
            emails = json.loads(emails_json)
            if isinstance(emails, list):
                return [email.lower().strip() for email in emails if email]
            logger.error("❌ UPLOAD_ALLOWED_EMAILS must be a JSON array or comma-separated list")
            return []
        except json.JSONDecodeError:
            cleaned = emails_json.strip().strip("[]")
            if "," in cleaned or "@" in cleaned:
                emails = [e.strip().lower() for e in cleaned.split(",") if e.strip() and "@" in e]
                if emails:
                    return emails
            logger.error("❌ Failed to parse UPLOAD_ALLOWED_EMAILS")
            return []

    def is_email_allowed(self, email: str) -> bool:
        """Check if an email is in the whitelist."""
        allowed = self.get_allowed_emails()
        return email.lower().strip() in allowed

    def clear_cache(self) -> None:
        """Clear cached emails (useful for testing)."""
        self._cached_emails = None
