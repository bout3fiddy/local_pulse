"""
Authentication helper for frontend API endpoints.

Provides token verification for edit endpoints.
"""
import logging
from typing import Optional
from fastapi import Header, HTTPException

from apps.shared.auth import get_current_user

logger = logging.getLogger(__name__)


async def verify_auth_token(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> str:
    """
    Verify Supabase JWT token and return user email.
    
    Reuses logic from apps/shared/auth.py but returns email string directly
    for use in edit endpoints.
    
    @type authorization: Optional[str]
    @param authorization: Authorization header (Bearer token)
    
    @rtype: str
    @return: Verified user email address
    
    @raises HTTPException: 401 if not authenticated
    """
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing Authorization header"
        )
    
    try:
        user = await get_current_user(authorization)
        email = user.get('email')
        if not email:
            raise HTTPException(
                status_code=401,
                detail="Token missing email claim"
            )
        return email.lower().strip()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token. Please sign in again."
        )
