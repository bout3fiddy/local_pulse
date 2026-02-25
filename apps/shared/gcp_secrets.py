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
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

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


SecretSourceName = Literal["environment", "secret_manager", "dotenv", "none"]


@dataclass(frozen=True)
class SecretResolutionContext:
    secret_name: str
    env_var_name: str
    required: bool


@dataclass(frozen=True)
class SecretResolution:
    source: SecretSourceName
    value: str | None = None
    error: SecretFetchError | None = None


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


def _resolve_from_environment(context: SecretResolutionContext) -> SecretResolution:
    value = os.getenv(context.env_var_name)
    if value:
        return SecretResolution(source="environment", value=value)
    return SecretResolution(source="environment")


def _resolve_from_secret_manager(context: SecretResolutionContext) -> SecretResolution:
    try:
        value = _get_secret_from_gcp(context.secret_name)
        return SecretResolution(source="secret_manager", value=value)
    except SecretFetchError as exc:
        return SecretResolution(source="secret_manager", error=exc)


def _resolve_from_dotenv(context: SecretResolutionContext) -> SecretResolution:
    _load_dotenv_once()
    value = os.getenv(context.env_var_name)
    return SecretResolution(source="dotenv", value=value)


def _build_secret_source_chain(*, in_cloud_run: bool) -> tuple[SecretSourceName, ...]:
    if in_cloud_run:
        return ("environment", "secret_manager")
    return ("environment", "dotenv")


def _resolve_secret(context: SecretResolutionContext, *, in_cloud_run: bool) -> SecretResolution:
    source_chain = _build_secret_source_chain(in_cloud_run=in_cloud_run)

    for source_name in source_chain:
        if source_name == "environment":
            result = _resolve_from_environment(context)
        elif source_name == "secret_manager":
            result = _resolve_from_secret_manager(context)
        else:
            result = _resolve_from_dotenv(context)

        if result.value:
            return result
        if result.error is not None:
            return result

    return SecretResolution(source="none")


def _enforce_required_policy(
    context: SecretResolutionContext,
    resolution: SecretResolution,
) -> str | None:
    if resolution.error is not None:
        if context.required:
            raise ValueError(
                f"Required secret '{context.secret_name}' could not be fetched from Secret Manager."
            ) from resolution.error
        logger.warning(
            "Optional secret '%s' unavailable in Secret Manager; treating as unset.",
            context.secret_name,
        )
        return None

    if resolution.value:
        return resolution.value

    if context.required:
        raise ValueError(
            f"Required secret '{context.secret_name}' not found. "
            f"Set {context.env_var_name} in environment or GCP Secret Manager."
        )
    return None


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
    context = SecretResolutionContext(
        secret_name=secret_name,
        env_var_name=env_var_name or secret_name,
        required=required,
    )
    resolution = _resolve_secret(context, in_cloud_run=_is_cloud_run())
    return _enforce_required_policy(context, resolution)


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
