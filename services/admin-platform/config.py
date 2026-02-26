"""Admin analytics configuration."""

from __future__ import annotations

import logging

from local_pulse.shared.auth_config import AuthConfigValues, auth_config_values_from_settings
from local_pulse.shared.settings import Settings, settings
from local_pulse.shared.settings import get_settings as get_shared_settings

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


def get_auth_config_values() -> AuthConfigValues:
    """Get auth-config values for admin auth config routes."""
    resolved = get_settings()
    return auth_config_values_from_settings(resolved)
