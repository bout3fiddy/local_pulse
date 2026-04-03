"""Shared OAuth token record for provider extractors."""

from dataclasses import dataclass


@dataclass(frozen=True)
class OAuthTokenRecord:
    """Normalized token payload returned by provider adapters."""

    access_token: str
    expires_in: int | None = None
