"""Provider-agnostic JWKS-based JWT verification.

The JWKS fetch, cache, signature verification, and claim validation logic is
identical for any provider that issues RS256 JWTs. The provider-specific parts
(JWKS URL, issuer list, claim extraction) are delegated to the AuthProvider
protocol.
"""

import logging
import time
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

from local_pulse.shared.auth_provider import (
    AuthInfrastructureError,
    AuthProvider,
    AuthTokenClaims,
    TokenValidationError,
)
from local_pulse.shared.http_client import async_http_client

logger = logging.getLogger(__name__)

JWKS_CACHE_TTL_SECONDS = 3600

ALL_TOKEN_VALIDATION_ERRORS: tuple[type[Exception], ...] = (
    BadSignatureError,
    ExpiredTokenError,
    InvalidKeyIdError,
    MissingClaimError,
    MissingKeyError,
    TokenValidationError,
)


def is_token_validation_error(exc: Exception) -> bool:
    """Return whether an exception came from JWT verification/claim validation."""
    return isinstance(exc, ALL_TOKEN_VALIDATION_ERRORS)


_CLAIMS_REGISTRY = JWTClaimsRegistry(
    leeway=30,
    sub={"essential": True},
    exp={"essential": True},
)


class JWTVerifier:
    """Provider-agnostic JWT verification using JWKS."""

    def __init__(self, provider: AuthProvider) -> None:
        self._provider = provider
        self._accepted_issuers = {self._normalize_issuer(i) for i in provider.accepted_issuers()}
        self._jwks_cache: KeySet | None = None
        self._jwks_cache_time: float = 0.0

    async def verify_token(self, token: str, *, _is_retry: bool = False) -> AuthTokenClaims:
        """Verify a JWT and return provider-normalized claims."""
        key_set = await self._fetch_jwks()
        try:
            claims = jwt.decode(token, key_set)
        except (BadSignatureError, InvalidKeyIdError, MissingKeyError):
            if self._jwks_cache is not None and not _is_retry:
                self.clear_jwks_cache()
                return await self.verify_token(token, _is_retry=True)
            raise

        payload: dict[str, Any] = claims.claims
        _CLAIMS_REGISTRY.validate(payload)
        self._validate_issuer(payload)

        return self._provider.extract_claims(payload)

    async def _fetch_jwks(self) -> KeySet:
        now = time.monotonic()
        if self._jwks_cache and (now - self._jwks_cache_time) < JWKS_CACHE_TTL_SECONDS:
            return self._jwks_cache
        jwks_url = self._provider.jwks_url()
        try:
            async with async_http_client(timeout=10.0) as client:
                response = await client.get(jwks_url)
                response.raise_for_status()
                jwks_data = response.json()
            self._jwks_cache = KeySet.import_key_set(jwks_data)
        except httpx.HTTPError as exc:
            raise AuthInfrastructureError(f"Failed to fetch JWKS from {jwks_url}") from exc
        except (TypeError, ValueError) as exc:
            raise AuthInfrastructureError(f"Invalid JWKS response from {jwks_url}") from exc
        self._jwks_cache_time = time.monotonic()
        return self._jwks_cache

    def _validate_issuer(self, payload: dict[str, Any]) -> None:
        issuer = payload.get("iss")
        if not isinstance(issuer, str) or not issuer.strip():
            raise TokenValidationError("Token missing iss claim")

        normalized = self._normalize_issuer(issuer)
        if normalized not in self._accepted_issuers:
            raise TokenValidationError(f"Invalid iss claim: {issuer!r}")

    @staticmethod
    def _normalize_issuer(value: str) -> str:
        stripped = value.strip()
        return stripped if stripped.endswith("/") else f"{stripped}/"

    def clear_jwks_cache(self) -> None:
        """Clear the JWKS cache. Exposed for testing."""
        self._jwks_cache = None
        self._jwks_cache_time = 0.0
