"""
Environment Detection Utilities

Provides centralized environment detection for all services.
Eliminates duplicated _is_cloud_run() functions across the codebase.

@summary: Environment detection utilities for Cloud Run and local development
"""

import os
from functools import lru_cache

from local_pulse.shared.settings import settings


@lru_cache(maxsize=1)
def is_cloud_run() -> bool:
    """
    Detect if running in Google Cloud Run.

    Cloud Run sets K_SERVICE environment variable automatically.
    Result is cached since environment doesn't change at runtime.

    @return: True if running in Cloud Run, False otherwise
    @rtype: bool
    """
    # Avoid instantiating Settings (which can trigger secret lookups) for this check.
    return os.getenv("K_SERVICE") is not None


@lru_cache(maxsize=1)
def get_environment() -> str:
    """
    Get current environment name.

    @return: Environment name (development, staging, production)
    @rtype: str
    """
    return settings.environment


@lru_cache(maxsize=1)
def get_gcp_project_id() -> str:
    """
    Get GCP project ID from environment.

    Checks multiple common environment variables used by GCP.

    @return: GCP project ID
    @rtype: str
    """
    return settings.gcp_project_id
