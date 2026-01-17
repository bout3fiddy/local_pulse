"""Admin analytics configuration."""

from __future__ import annotations

import logging

from apps.shared.settings import Settings, settings
from apps.shared.settings import get_settings as get_shared_settings

logger = logging.getLogger(__name__)


def get_settings() -> Settings:
    """Get shared settings with admin analytics validation."""
    resolved = get_shared_settings()

    if not resolved.supabase_database_url:
        if resolved.visual_test_mode:
            logger.warning("VISUAL_TEST_MODE: running without database")
            return resolved
        raise ValueError("SUPABASE_DATABASE_URL not found. Set it in env or Secret Manager.")

    return resolved


def get_admin_allowlist() -> list[str]:
    return settings.analytics_admin_emails
