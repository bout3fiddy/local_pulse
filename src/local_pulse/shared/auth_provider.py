"""Provider-agnostic authentication abstraction.

Defines the protocol that any auth provider must implement, shared error types,
and a factory to instantiate the configured provider.
"""

from typing import Any, Protocol, TypedDict

from local_pulse.shared.settings import settings


class AuthTokenClaims(TypedDict):
    """Provider-agnostic claims extracted from a verified JWT."""

    user_id: str
    email: str | None
    session_id: str | None


class TokenValidationError(ValueError):
    """Raised for JWT claim validation failures (bad signature, expired, etc.)."""


class AuthInfrastructureError(RuntimeError):
    """Raised when auth verification infrastructure is unavailable (JWKS fetch failure, etc.)."""


class AuthProvider(Protocol):
    """Interface that any auth provider must implement."""

    @property
    def provider_name(self) -> str: ...

    def jwks_url(self) -> str:
        """Return the JWKS endpoint URL for this provider."""
        ...

    def accepted_issuers(self) -> list[str]:
        """Return acceptable JWT issuer values."""
        ...

    def extract_claims(self, raw_claims: dict[str, Any]) -> AuthTokenClaims:
        """Normalize provider-specific JWT claims into AuthTokenClaims."""
        ...


def get_auth_provider() -> AuthProvider:
    """Instantiate the configured auth provider."""
    provider = settings.auth_provider
    if provider == "hanko":
        from local_pulse.shared.providers.hanko import HankoProvider

        if not settings.hanko_api_url:
            raise RuntimeError("HANKO_API_URL is required when AUTH_PROVIDER=hanko")
        return HankoProvider(settings.hanko_api_url)
    raise ValueError(f"Unknown auth provider: {provider!r}")
