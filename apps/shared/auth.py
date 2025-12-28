"""Authentication utilities for FastAPI services."""

import logging
from typing import Any, Optional

from fastapi import Header, HTTPException

logger = logging.getLogger(__name__)


def get_gcp_identity_token(audience: str) -> Optional[str]:
    """
    Get Google Cloud identity token for service-to-service authentication.

    Used for authenticated calls between Cloud Run services.
    Returns None in local development (services are unauthenticated locally).

    @param audience: Target service URL (e.g., model service URL)
    @return: Identity token or None if not in Cloud Run
    """
    try:
        import google.auth.transport.requests
        from google.auth import default
        from google.oauth2 import id_token

        credentials, _ = default()
        request = google.auth.transport.requests.Request()

        token = id_token.fetch_id_token(request, audience)
        return token
    except Exception as e:
        logger.debug(f"Could not get identity token (expected in local dev): {e}")
        return None


async def get_current_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> dict[str, Any]:
    """
    Verify user authentication via Supabase JWT.

    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)

    @rtype: Dict[str, Any]
    @return: User dict with 'id', 'email', and optional 'user_metadata'

    @raises HTTPException: 401 if not authenticated
    """
    if not authorization:
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401, detail="Invalid Authorization header format. Expected: Bearer <token>"
        )

    token = authorization[7:]  # Remove "Bearer "

    try:
        from apps.shared.supabase_client import get_supabase_client

        supabase = get_supabase_client()
        response = supabase.auth.get_user(token)

        if not response.user:
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        user = response.user
        logger.debug(f"✅ Auth verified: {user.email}")

        return {"id": str(user.id), "email": user.email, "user_metadata": user.user_metadata or {}}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Auth error: {e}")
        raise HTTPException(status_code=401, detail="Authentication failed") from e


async def get_optional_user(
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> Optional[dict[str, Any]]:
    """
    Return user if authenticated, None otherwise (no error).

    Useful for routes that work for both authenticated and anonymous users.

    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)

    @rtype: Optional[Dict[str, Any]]
    @return: User dict if authenticated, None otherwise
    """
    if not authorization:
        return None

    try:
        return await get_current_user(authorization)
    except HTTPException:
        return None
