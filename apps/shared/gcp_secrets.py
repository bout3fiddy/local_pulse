"""
GCP Secret Manager Utilities

Provides centralized secret management for all services.
Eliminates duplicated _get_secret_from_gcp() functions across the codebase.

Features:
- Automatic environment detection (Cloud Run vs local)
- Fallback to environment variables and .env files
- Caching to avoid repeated API calls
- Consistent error handling

@summary: GCP Secret Manager client and utilities
"""

import logging
import os
import sys
from functools import lru_cache

from dotenv import load_dotenv
from google.api_core.exceptions import NotFound
from google.cloud import secretmanager


def _is_cloud_run() -> bool:
    """Detect Cloud Run based on K_SERVICE (kept local to avoid import cycles)."""
    return os.getenv("K_SERVICE") is not None


def _get_gcp_project_id() -> str:
    """Resolve GCP project ID from standard env vars (local fallback)."""
    project_id = (
        os.getenv("GCP_PROJECT")
        or os.getenv("GCLOUD_PROJECT")
        or os.getenv("GOOGLE_CLOUD_PROJECT")
        or os.getenv("GCP_PROJECT_ID")
    )
    if project_id:
        return project_id
    if _is_cloud_run():
        raise RuntimeError("GCP project ID must be set in Cloud Run")
    return "local-dev-project"


logger = logging.getLogger(__name__)

# Cache for loaded secrets to avoid repeated API calls
_secret_cache: dict[str, str] = {}


class SecretFetchError(RuntimeError):
    """Raised when Secret Manager fetch fails for non-NotFound reasons."""


def _get_secret_from_gcp(secret_name: str, project_id: str | None = None) -> str | None:
    """
    Fetch secret from Google Cloud Secret Manager.

    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID (defaults to environment detection)
    @type project_id: Optional[str]
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    # Check cache first
    cache_key = f"{project_id or 'default'}:{secret_name}"
    if cache_key in _secret_cache:
        return _secret_cache[cache_key]

    try:
        client = secretmanager.SecretManagerServiceClient()
        project = project_id or _get_gcp_project_id()
        name = f"projects/{project}/secrets/{secret_name}/versions/latest"

        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")

        # Cache the result
        _secret_cache[cache_key] = secret_value

        logger.debug(f"Loaded secret '{secret_name}' from Secret Manager")
        return secret_value

    except NotFound:
        logger.info("Secret '%s' not found in Secret Manager", secret_name)
        return None
    except Exception as e:
        logger.error("Secret '%s' fetch failed: %s", secret_name, e, exc_info=True)
        raise SecretFetchError(f"Failed to fetch secret '{secret_name}' from Secret Manager") from e


def _load_dotenv_once() -> None:
    """Load .env file once (idempotent)."""
    if "pytest" in sys.modules:
        return
    if getattr(_load_dotenv_once, "_loaded", False):
        return

    try:
        load_dotenv()
        _load_dotenv_once._loaded = True  # type: ignore[attr-defined]
        logger.debug("Loaded .env file")
    except Exception as e:
        # Safe fallback: .env is optional in local dev; continue with env only.
        logger.debug("Failed to load .env file: %s", e)


def get_secret(
    secret_name: str,
    env_var_name: str | None = None,
    *,
    required: bool = False,
) -> str | None:
    """
    Get secret value with automatic environment detection.

    Priority:
    1. Environment variable (if already set)
    2. Google Secret Manager (if running in Cloud Run)
    3. .env file (if running locally)

    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param env_var_name: Name of environment variable (defaults to secret_name)
    @type env_var_name: Optional[str]
    @param required: If True, raises ValueError when secret not found
    @type required: bool
    @return: Secret value or None
    @rtype: Optional[str]
    @raises ValueError: If required=True and secret not found

    Example:
        >>> api_key = get_secret("OPENROUTER_API_KEY")
        >>> db_url = get_secret("DATABASE_URL", required=True)
    """
    if env_var_name is None:
        env_var_name = secret_name

    # Check if already set in environment
    value = os.getenv(env_var_name)
    if value:
        return value

    # Detect environment and fetch accordingly
    if _is_cloud_run():
        try:
            value = _get_secret_from_gcp(secret_name)
        except SecretFetchError as exc:
            if required:
                raise ValueError(
                    f"Required secret '{secret_name}' could not be fetched from Secret Manager."
                ) from exc
            logger.warning(
                "Optional secret '%s' unavailable in Secret Manager; treating as unset.",
                secret_name,
            )
            value = None
    else:
        # Running locally - load from .env
        _load_dotenv_once()
        value = os.getenv(env_var_name)

    if required and not value:
        raise ValueError(
            f"Required secret '{secret_name}' not found. "
            f"Set {env_var_name} in environment or GCP Secret Manager."
        )

    return value


@lru_cache(maxsize=1)
def get_database_url() -> str:
    """
    Get database URL from environment or Secret Manager.

    @return: PostgreSQL connection string
    @rtype: str
    @raises ValueError: If database URL not found
    """
    url = get_secret("SUPABASE_DATABASE_URL", required=True)
    if url is None:
        raise ValueError("SUPABASE_DATABASE_URL not found")
    return url


def clear_secret_cache() -> None:
    """
    Clear the secret cache.

    Useful for testing or when secrets need to be reloaded.
    """
    global _secret_cache
    _secret_cache = {}
    get_database_url.cache_clear()
