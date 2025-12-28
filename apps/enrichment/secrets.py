"""
Secrets Management for Enrichment Worker

Thin wrapper around shared secrets module with enrichment-specific load_all_secrets().
"""

import logging
import os
from typing import Optional

from apps.shared.environment import is_cloud_run
from apps.shared.gcp_secrets import get_secret

logger = logging.getLogger(__name__)


def load_all_secrets() -> dict[str, Optional[str]]:
    """
    Load all required secrets for enrichment worker.

    Fetches secrets from Secret Manager (Cloud Run) or .env (local),
    then sets them as environment variables for other parts of the code.

    @return: Dictionary of secret names to values
    """
    if not is_cloud_run():
        logger.info("Running locally - loading secrets from .env")
    else:
        logger.info("Running in Cloud Run - fetching secrets from Secret Manager")

    database_url = get_secret("SUPABASE_DATABASE_URL")

    secrets = {
        "DATABASE_URL": database_url,
        "OPENROUTER_API_KEY": get_secret("OPENROUTER_API_KEY"),
        "TEXT_MODEL": get_secret("TEXT_MODEL"),
        "MULTIMODAL_MODEL": get_secret("MULTIMODAL_MODEL"),
        "GOOGLE_PLACES_API_KEY": get_secret("GOOGLE_PLACES_API_KEY"),
        "SPOTIFY_CLIENT_ID": get_secret("SPOTIFY_CLIENT_ID"),
        "SPOTIFY_CLIENT_SECRET": get_secret("SPOTIFY_CLIENT_SECRET"),
        "EXA_API_KEY": get_secret("EXA_API_KEY"),
    }

    for key, value in secrets.items():
        if value:
            os.environ[key] = value

    loaded = [k for k, v in secrets.items() if v]
    missing = [k for k, v in secrets.items() if not v]

    logger.info(f"Loaded {len(loaded)} secrets: {', '.join(loaded)}")
    if missing:
        logger.warning(f"Missing secrets: {', '.join(missing)}")

    return secrets
