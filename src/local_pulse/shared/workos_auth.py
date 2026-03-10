"""WorkOS AuthKit JWT verification for FastAPI services."""

import logging
import time
import uuid
from typing import Any

import httpx
from joserfc import jwt
from joserfc.errors import (
    BadSignatureError,
    ExpiredTokenError,
    InvalidKeyIdError,
    MissingClaimError,
    MissingKeyError,
)
from joserfc.jwk import KeySet
from joserfc.jwt import JWTClaimsRegistry

from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)

# JWKS cache
_jwks_cache: KeySet | None = None
_jwks_cache_time: float = 0.0
JWKS_CACHE_TTL_SECONDS = 3600  # 1 hour
WORKOS_ISSUER = "https://api.workos.com/"
WORKOS_AUTHKIT_TOKEN_AUDIENCE = "https://api.workos.com/x/authkit"


class WorkOSTokenValidationError(ValueError):
    """Raised for local WorkOS token claim validation failures."""


class WorkOSAuthInfrastructureError(RuntimeError):
    """Raised when WorkOS verification infrastructure is unavailable."""


WORKOS_TOKEN_VALIDATION_EXCEPTIONS = (
    BadSignatureError,
    ExpiredTokenError,
    InvalidKeyIdError,
    MissingClaimError,
    MissingKeyError,
    WorkOSTokenValidationError,
)


def _normalize_issuer(value: str) -> str:
    stripped = value.strip()
    return stripped if stripped.endswith("/") else f"{stripped}/"


def _workos_user_management_issuer(client_id: str) -> str:
    return _normalize_issuer(f"https://api.workos.com/user_management/{client_id}")


def _audience_variants(value: str) -> set[str]:
    stripped = value.strip()
    if not stripped:
        return set()

    variants = {stripped}
    if stripped.startswith(("http://", "https://")):
        variants.add(_normalize_issuer(stripped))
        if stripped.endswith("/"):
            variants.add(stripped.rstrip("/"))
    return variants


def _get_jwks_url() -> str:
    client_id = settings.workos_client_id
    if not client_id:
        raise RuntimeError("WORKOS_CLIENT_ID is required for JWT verification")
    return f"https://api.workos.com/sso/jwks/{client_id}"


async def _fetch_jwks() -> KeySet:
    global _jwks_cache, _jwks_cache_time
    now = time.monotonic()
    if _jwks_cache and (now - _jwks_cache_time) < JWKS_CACHE_TTL_SECONDS:
        return _jwks_cache
    try:
        async with async_http_client(timeout=10.0) as client:
            response = await client.get(_get_jwks_url())
            response.raise_for_status()
            jwks_data = response.json()
        _jwks_cache = KeySet.import_key_set(jwks_data)
    except httpx.HTTPError as exc:
        raise WorkOSAuthInfrastructureError("Failed to fetch WorkOS JWKS") from exc
    except (TypeError, ValueError) as exc:
        raise WorkOSAuthInfrastructureError("Invalid WorkOS JWKS response") from exc
    _jwks_cache_time = now
    return _jwks_cache


def _claims_registry() -> JWTClaimsRegistry:
    return JWTClaimsRegistry(
        leeway=30,
        sub={"essential": True},
        exp={"essential": True},
    )


def _validate_issuer(payload: dict[str, Any]) -> None:
    issuer = payload.get("iss")
    if not isinstance(issuer, str) or not issuer.strip():
        raise WorkOSTokenValidationError("Token missing iss claim")

    normalized_issuer = _normalize_issuer(issuer)
    # Hosted AuthKit session tokens can use a client-scoped user_management issuer.
    allowed_issuers = {
        _normalize_issuer(WORKOS_ISSUER),
        _normalize_issuer(WORKOS_AUTHKIT_TOKEN_AUDIENCE),
    }
    client_id = settings.workos_client_id
    if isinstance(client_id, str) and client_id.strip():
        allowed_issuers.add(_workos_user_management_issuer(client_id.strip()))
    configured_issuer = settings.workos_token_issuer
    if isinstance(configured_issuer, str) and configured_issuer.strip():
        allowed_issuers.add(_normalize_issuer(configured_issuer))

    if normalized_issuer not in allowed_issuers:
        raise WorkOSTokenValidationError("Invalid iss claim")


def _validate_optional_audience(payload: dict[str, Any]) -> None:
    """
    Validate `aud` only when WorkOS includes it.

    Hosted AuthKit access tokens may omit `aud` entirely or set it to the AuthKit
    API audience instead of the client id. Accept the token shapes WorkOS actually
    emits, but still reject unrelated audiences when the claim is present.
    """
    audience = payload.get("aud")
    if audience is None:
        return

    allowed_audiences = _audience_variants(WORKOS_AUTHKIT_TOKEN_AUDIENCE)
    client_id = settings.workos_client_id
    if client_id:
        allowed_audiences.update(_audience_variants(client_id))
        allowed_audiences.update(
            _audience_variants(f"https://api.workos.com/user_management/{client_id.strip()}")
        )
    configured_issuer = settings.workos_token_issuer
    if isinstance(configured_issuer, str) and configured_issuer.strip():
        allowed_audiences.update(_audience_variants(configured_issuer))

    if isinstance(audience, str):
        if not _audience_variants(audience).intersection(allowed_audiences):
            raise WorkOSTokenValidationError("Invalid aud claim")
        return

    if isinstance(audience, list):
        if not any(
            isinstance(candidate, str)
            and _audience_variants(candidate).intersection(allowed_audiences)
            for candidate in audience
        ):
            raise WorkOSTokenValidationError("Invalid aud claim")
        return

    raise WorkOSTokenValidationError("Invalid aud claim type")


async def verify_workos_token(token: str, *, _is_retry: bool = False) -> dict[str, Any]:
    """
    Verify a WorkOS JWT access token and return user claims.

    Returns dict with 'id', 'email', 'user_metadata' keys
    to match the existing Supabase auth return shape.
    """
    key_set = await _fetch_jwks()
    try:
        claims = jwt.decode(token, key_set)
    except (BadSignatureError, InvalidKeyIdError, MissingKeyError):
        if _jwks_cache is not None and not _is_retry:
            clear_jwks_cache()
            return await verify_workos_token(token, _is_retry=True)
        raise

    payload = claims.claims
    _claims_registry().validate(payload)
    _validate_issuer(payload)
    _validate_optional_audience(payload)

    user_id = str(payload.get("sub") or "").strip()
    email = payload.get("email", "")
    if not user_id:
        raise WorkOSTokenValidationError("Token missing sub claim")

    return {
        "id": user_id,
        "workos_user_id": user_id,
        "email": email,
        "user_metadata": {
            "workos_session_id": payload.get("sid"),
            "org_id": payload.get("org_id"),
            "role": payload.get("role"),
            "permissions": payload.get("permissions", []),
        },
    }


def is_workos_token_validation_error(exc: Exception) -> bool:
    """Return whether an exception came from JWT verification/claim validation."""
    return isinstance(exc, WORKOS_TOKEN_VALIDATION_EXCEPTIONS)


async def resolve_internal_user_id(
    pool: Any,
    workos_user_id: str,
    email: str,
) -> str:
    """
    Resolve the internal user ID for a WorkOS user.

    If the user has a legacy Supabase account (matched by email),
    return the legacy UUID. Otherwise, generate a new UUID.
    Creates the mapping row on first encounter.
    """
    # Check existing mapping
    row = await pool.fetchrow(
        "SELECT legacy_user_id FROM user_identity_map WHERE workos_user_id = $1",
        workos_user_id,
    )
    if row and row["legacy_user_id"]:
        return str(row["legacy_user_id"])

    normalized_email = email.lower().strip()

    # First login: check if email matches an existing profile
    legacy_row = await pool.fetchrow(
        "SELECT id FROM user_profiles WHERE email = $1",
        normalized_email,
    )
    legacy_id = legacy_row["id"] if legacy_row else None

    if not legacy_id:
        # New user: generate a UUID (WorkOS IDs are TEXT, DB columns are UUID)
        legacy_id = uuid.uuid4()

    if row:
        await pool.execute(
            """
            UPDATE user_identity_map
            SET legacy_user_id = $2, email = $3
            WHERE workos_user_id = $1
            """,
            workos_user_id,
            legacy_id,
            normalized_email,
        )
    else:
        await pool.execute(
            """
            INSERT INTO user_identity_map (workos_user_id, legacy_user_id, email)
            VALUES ($1, $2, $3)
            ON CONFLICT (workos_user_id) DO UPDATE
            SET legacy_user_id = EXCLUDED.legacy_user_id,
                email = EXCLUDED.email
            """,
            workos_user_id,
            legacy_id,
            normalized_email,
        )

    return str(legacy_id)


async def get_identity_map_entry(
    pool: Any,
    workos_user_id: str,
) -> dict[str, str] | None:
    """Fetch the persisted Local Pulse identity mapping for a WorkOS user."""
    row = await pool.fetchrow(
        "SELECT legacy_user_id, email FROM user_identity_map WHERE workos_user_id = $1",
        workos_user_id,
    )
    if not row:
        return None

    legacy_user_id = row["legacy_user_id"]
    email = row["email"]
    result: dict[str, str] = {}
    if legacy_user_id:
        result["legacy_user_id"] = str(legacy_user_id)
    if isinstance(email, str) and email.strip():
        result["email"] = email.lower().strip()
    return result or None


def clear_jwks_cache() -> None:
    """Clear the JWKS cache (for testing)."""
    global _jwks_cache, _jwks_cache_time
    _jwks_cache = None
    _jwks_cache_time = 0.0
