"""
Environment Detection Utilities

Provides centralized environment detection for deployment environments.

@summary: Environment detection utilities for deployment environments
"""

from functools import lru_cache

from local_pulse.shared.settings import settings


@lru_cache(maxsize=1)
def get_environment() -> str:
    """
    Get current environment name.

    @return: Environment name (development, staging, production)
    @rtype: str
    """
    return settings.environment
