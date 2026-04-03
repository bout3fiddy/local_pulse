"""Hanko auth provider adapter.

Implements the AuthProvider protocol for Hanko Cloud / self-hosted Hanko.

Key differences from WorkOS:
- JWKS at {api_url}/.well-known/jwks.json
- Issuer is the Hanko API URL
- Email is a nested object: {"address": "...", "is_primary": true, "is_verified": true}
- User ID in `sub` claim (UUID)
- Session ID in `session_id` claim
"""

from typing import Any

from local_pulse.shared.auth_provider import AuthTokenClaims, TokenValidationError
from local_pulse.shared.text_utils import normalize_email


class HankoProvider:
    """AuthProvider implementation for Hanko."""

    def __init__(self, api_url: str) -> None:
        self._api_url = api_url.rstrip("/")

    @property
    def provider_name(self) -> str:
        return "hanko"

    def jwks_url(self) -> str:
        return f"{self._api_url}/.well-known/jwks.json"

    def accepted_issuers(self) -> list[str]:
        return [self._api_url]

    def extract_claims(self, raw_claims: dict[str, Any]) -> AuthTokenClaims:
        user_id = str(raw_claims.get("sub") or "").strip()
        if not user_id:
            raise TokenValidationError("Token missing sub claim")

        email = self._extract_email(raw_claims)
        session_id = raw_claims.get("session_id")

        return AuthTokenClaims(
            user_id=user_id,
            email=email,
            session_id=str(session_id) if session_id else None,
        )

    @staticmethod
    def _extract_email(raw_claims: dict[str, Any]) -> str | None:
        """Extract email from Hanko's nested email claim structure.

        Only returns the email when ``is_verified`` is true to prevent
        identity-takeover via unverified email addresses during provider
        migration (identity mapping links accounts by email).
        """
        email_claim = raw_claims.get("email")
        if email_claim is None:
            return None
        # Hanko nests email as {"address": "...", "is_primary": bool, "is_verified": bool}
        if isinstance(email_claim, dict):
            if not email_claim.get("is_verified"):
                return None
            address = email_claim.get("address")
            return normalize_email(str(address)) if address else None
        # Fall back to plain string if the format changes
        if isinstance(email_claim, str):
            return normalize_email(email_claim)
        return None
