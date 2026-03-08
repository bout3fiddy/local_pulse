"""
Secret Resolution Utilities

Provides centralized secret management for all services.
Resolves secrets from environment variables and .env files.

Features:
- Environment variable lookup
- Fallback to .env files for local development
- Consistent error handling

@summary: Secret resolution from environment and dotenv
"""

import logging
import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

SecretSourceName = Literal["environment", "dotenv", "none"]
QUOTE_CHARS = frozenset({"'", '"'})
QUOTED_SECRET_MIN_LENGTH = 2


@dataclass(frozen=True)
class SecretResolutionContext:
    secret_name: str
    env_var_name: str
    required: bool


@dataclass(frozen=True)
class SecretResolution:
    source: SecretSourceName
    value: str | None = None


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


def _normalize_secret_value(value: str | None) -> str | None:
    if value is None:
        return None

    normalized = value.strip()
    if (
        len(normalized) >= QUOTED_SECRET_MIN_LENGTH
        and normalized[0] == normalized[-1]
        and normalized[0] in QUOTE_CHARS
    ):
        normalized = normalized[1:-1].strip()

    return normalized or None


def _resolve_from_environment(context: SecretResolutionContext) -> SecretResolution:
    value = _normalize_secret_value(os.getenv(context.env_var_name))
    if value:
        return SecretResolution(source="environment", value=value)
    return SecretResolution(source="environment")


def _resolve_from_dotenv(context: SecretResolutionContext) -> SecretResolution:
    _load_dotenv_once()
    value = _normalize_secret_value(os.getenv(context.env_var_name))
    return SecretResolution(source="dotenv", value=value)


def _build_secret_source_chain() -> tuple[SecretSourceName, ...]:
    return ("environment", "dotenv")


def _resolve_secret(context: SecretResolutionContext) -> SecretResolution:
    source_chain = _build_secret_source_chain()

    for source_name in source_chain:
        if source_name == "environment":
            result = _resolve_from_environment(context)
        else:
            result = _resolve_from_dotenv(context)

        if result.value:
            return result

    return SecretResolution(source="none")


def _enforce_required_policy(
    context: SecretResolutionContext,
    resolution: SecretResolution,
) -> str | None:
    if resolution.value:
        return resolution.value

    if context.required:
        raise ValueError(
            f"Required secret '{context.secret_name}' not found. "
            f"Set {context.env_var_name} in environment or .env file."
        )
    return None


def get_secret(
    secret_name: str,
    env_var_name: str | None = None,
    *,
    required: bool = False,
) -> str | None:
    """
    Get secret value from environment or .env file.

    Priority:
    1. Environment variable (if already set)
    2. .env file

    @param secret_name: Logical name of the secret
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
    resolution = _resolve_secret(context)
    return _enforce_required_policy(context, resolution)


@lru_cache(maxsize=1)
def get_database_url() -> str:
    """
    Get database URL from environment or .env file.

    @return: PostgreSQL connection string
    @rtype: str
    @raises ValueError: If database URL not found
    """
    url = get_secret("DATABASE_URL") or get_secret("SUPABASE_DATABASE_URL", required=True)
    if url is None:  # unreachable: required=True raises, but keeps type-checker happy
        raise ValueError("DATABASE_URL not found")
    return url


def clear_secret_cache() -> None:
    """
    Clear cached state.

    Useful for testing or when secrets need to be reloaded.
    """
    get_database_url.cache_clear()
