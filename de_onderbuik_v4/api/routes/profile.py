"""
Profile API Routes - User Profile Management Endpoints

Purpose:
    REST API endpoints for user profile operations including
    profile creation, preferences, and data export.

Critical Components:
    - Profile creation/retrieval endpoints
    - Preference management endpoints
    - Session-based user identification
    - Data export endpoints

Navigation Guide:
    1. GET /profile - Get or create user profile
    2. PUT /profile - Update profile info
    3. PUT /profile/preferences - Update preferences
    4. GET /profile/export - Export user data
    5. DELETE /profile - Delete profile

Design Decisions:
    - Auto-create profiles on first access
    - Session-based identification
    - Granular preference updates
    - Simple JSON export

Dependencies:
    - Used by: Frontend, CLI tools
    - Depends on: ProfileManager, SessionMiddleware
    - External: None

Performance Notes:
    - Profile access: <50ms
    - Preference update: <30ms
    - Data export: <500ms
    - Memory usage: <5MB per concurrent request
"""

from typing import Optional, Dict, Any, List
from datetime import datetime

from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel, Field

from ...core.profile.profile_manager import ProfileManager
from ...core.models.user_model import UserModel, UserPreferences
from ..middleware.session import (
    get_current_user_context, 
    get_current_session_id,
    UserContext
)
from ...core.observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

class ProfileCreateRequest(BaseModel):
    """Request model for profile creation."""
    email: Optional[str] = Field(None, pattern=r'^[^@]+@[^@]+\.[^@]+$')
    name: Optional[str] = Field(None, max_length=100)
    language: str = Field("en", pattern=r'^(en|nl|de|fr|es|pt|zh|ru)$')

class ProfileUpdateRequest(BaseModel):
    """Request model for profile updates."""
    name: Optional[str] = Field(None, max_length=100)
    email: Optional[str] = Field(None, pattern=r'^[^@]+@[^@]+\.[^@]+$')

class PreferencesUpdateRequest(BaseModel):
    """Request model for preference updates."""
    language: Optional[str] = Field(None, pattern=r'^(en|nl|de|fr|es|pt|zh|ru)$')
    city: Optional[str] = Field(None, max_length=100)
    max_distance_km: Optional[int] = Field(None, ge=1, le=100)
    categories: Optional[List[str]] = None
    price_range_min: Optional[float] = Field(None, ge=0)
    price_range_max: Optional[float] = Field(None, ge=0)
    notification_enabled: Optional[bool] = None

class InteractionTrackRequest(BaseModel):
    """Request model for interaction tracking."""
    interaction_type: str = Field(..., pattern=r'^(search|event_click|venue_interest|preference_implicit)$')
    data: Dict[str, Any] = Field(default_factory=dict)

class ProfileResponse(BaseModel):
    """Response model for profile data."""
    id: str
    email: Optional[str]
    display_name: Optional[str]
    preferences: Dict[str, Any]
    created_at: datetime
    last_active: datetime
    total_searches: int
    is_anonymous: bool

class SessionResponse(BaseModel):
    """Response model for session data."""
    session_id: str
    user_id: Optional[str]
    is_anonymous: bool
    created_at: datetime
    preferences: Optional[Dict[str, Any]]

class PersonalizationResponse(BaseModel):
    """Response model for personalization context."""
    is_anonymous: bool
    user_id: Optional[str]
    language: str
    location: Optional[str]
    preferences: Dict[str, Any]
    history: Dict[str, Any]

# ============================================================================
# ROUTER SETUP
# ============================================================================

def create_profile_router(profile_manager: ProfileManager) -> APIRouter:
    """
    Create profile router with profile manager dependency.
    
    @param profile_manager: Profile manager instance
    @type profile_manager: ProfileManager
    @return: Configured router
    @rtype: APIRouter
    """
    router = APIRouter(prefix="/api/v1/profile", tags=["profile"])

    # ============================================================================
    # PROFILE ENDPOINTS
    # ============================================================================

    @router.get("/", response_model=ProfileResponse)
    async def get_or_create_profile(
        request: Request,
        session_id: str = Depends(get_current_session_id),
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Get or create user profile.
        
        @param session_id: Session ID from middleware
        @param user_context: User context from middleware
        @return: Profile data
        @raises HTTPException: If profile operations fail
        """
        try:
            # Get existing profile or return session info
            if user_context.profile:
                profile = user_context.profile
            else:
                # Create anonymous profile info
                return ProfileResponse(
                    id=f"anonymous_{session_id}",
                    email=None,
                    display_name=None,
                    preferences=UserPreferences().model_dump(),
                    created_at=datetime.now(),
                    last_active=datetime.now(),
                    total_searches=0,
                    is_anonymous=True
                )

            return ProfileResponse(
                id=profile.id,
                email=profile.email,
                display_name=profile.display_name,
                preferences=profile.preferences.model_dump(),
                created_at=profile.created_at,
                last_active=profile.last_active,
                total_searches=profile.total_searches,
                is_anonymous=False
            )

        except Exception as e:
            logger.error(f"Failed to get profile: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to retrieve profile")

    @router.post("/", response_model=ProfileResponse)
    async def create_profile(
        create_request: ProfileCreateRequest,
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Create new user profile.
        
        @param create_request: Profile creation data
        @param session_id: Session ID from middleware
        @return: Created profile
        @raises HTTPException: If profile creation fails
        """
        try:
            profile = await profile_manager.create_or_get_profile(
                session_id=session_id,
                email=create_request.email,
                name=create_request.name,
                language=create_request.language
            )

            logger.info(
                f"Profile created via API: {profile.id}",
                extra={"session_id": session_id, "user_id": profile.id}
            )

            return ProfileResponse(
                id=profile.id,
                email=profile.email,
                display_name=profile.display_name,
                preferences=profile.preferences.model_dump(),
                created_at=profile.created_at,
                last_active=profile.last_active,
                total_searches=profile.total_searches,
                is_anonymous=False
            )

        except Exception as e:
            logger.error(f"Failed to create profile: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to create profile")

    @router.put("/", response_model=ProfileResponse)
    async def update_profile(
        update_request: ProfileUpdateRequest,
        session_id: str = Depends(get_current_session_id),
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Update user profile.
        
        @param update_request: Profile update data
        @param session_id: Session ID from middleware
        @param user_context: User context from middleware
        @return: Updated profile
        @raises HTTPException: If update fails or user not found
        """
        if user_context.is_anonymous:
            raise HTTPException(status_code=401, detail="Profile required")

        try:
            profile = user_context.profile
            
            # Update fields
            if update_request.name is not None:
                profile.display_name = update_request.name
            if update_request.email is not None:
                profile.email = update_request.email

            # Save updates
            success = await profile_manager.users.update_user(profile)
            if not success:
                raise HTTPException(status_code=500, detail="Failed to update profile")

            return ProfileResponse(
                id=profile.id,
                email=profile.email,
                display_name=profile.display_name,
                preferences=profile.preferences.model_dump(),
                created_at=profile.created_at,
                last_active=profile.last_active,
                total_searches=profile.total_searches,
                is_anonymous=False
            )

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to update profile: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to update profile")

    # ============================================================================
    # PREFERENCES ENDPOINTS
    # ============================================================================

    @router.put("/preferences")
    async def update_preferences(
        preferences_request: PreferencesUpdateRequest,
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Update user preferences.
        
        @param preferences_request: Preferences update data
        @param session_id: Session ID from middleware
        @return: Success message
        @raises HTTPException: If update fails
        """
        try:
            # Convert to dict, excluding None values
            preferences = {
                k: v for k, v in preferences_request.model_dump().items()
                if v is not None
            }

            if not preferences:
                raise HTTPException(status_code=400, detail="No preferences provided")

            success = await profile_manager.update_preferences(session_id, preferences)
            if not success:
                raise HTTPException(status_code=404, detail="Profile not found")

            logger.info(
                f"Preferences updated: {session_id}",
                extra={"session_id": session_id, "preferences": list(preferences.keys())}
            )

            return {"message": "Preferences updated successfully"}

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to update preferences: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to update preferences")

    @router.get("/preferences")
    async def get_preferences(
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Get user preferences.
        
        @param user_context: User context from middleware
        @return: User preferences
        """
        if user_context.is_anonymous:
            return UserPreferences().model_dump()
        
        return user_context.preferences.model_dump() if user_context.preferences else UserPreferences().model_dump()

    # ============================================================================
    # INTERACTION TRACKING
    # ============================================================================

    @router.post("/track")
    async def track_interaction(
        track_request: InteractionTrackRequest,
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Track user interaction for preference learning.
        
        @param track_request: Interaction tracking data
        @param session_id: Session ID from middleware
        @return: Success message
        """
        try:
            success = await profile_manager.track_interaction(
                session_id=session_id,
                interaction_type=track_request.interaction_type,
                data=track_request.data
            )

            return {"message": "Interaction tracked successfully", "tracked": success}

        except Exception as e:
            logger.error(f"Failed to track interaction: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to track interaction")

    # ============================================================================
    # PERSONALIZATION
    # ============================================================================

    @router.get("/personalization", response_model=PersonalizationResponse)
    async def get_personalization_context(
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Get personalization context for AI integration.
        
        @param session_id: Session ID from middleware
        @return: Personalization context
        """
        try:
            context = await profile_manager.get_personalization_context(session_id)
            
            return PersonalizationResponse(**context)

        except Exception as e:
            logger.error(f"Failed to get personalization context: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to get personalization context")

    # ============================================================================
    # SESSION MANAGEMENT
    # ============================================================================

    @router.get("/session", response_model=SessionResponse)
    async def get_session_info(
        session_id: str = Depends(get_current_session_id),
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Get current session information.
        
        @param session_id: Session ID from middleware
        @param user_context: User context from middleware
        @return: Session information
        """
        session_data = profile_manager.get_session(session_id)
        
        return SessionResponse(
            session_id=session_id,
            user_id=user_context.user_id,
            is_anonymous=user_context.is_anonymous,
            created_at=session_data.created_at if session_data else datetime.now(),
            preferences=user_context.preferences.model_dump() if user_context.preferences else None
        )

    @router.post("/session/switch")
    async def switch_user(
        create_request: ProfileCreateRequest,
        request: Request
    ):
        """
        Switch user (create new session).
        
        @param create_request: New user data
        @return: New session info
        """
        try:
            # Create new session
            new_session_id = profile_manager.create_session(
                user_email=create_request.email,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get('user-agent')
            )

            # Create or link profile
            if create_request.email:
                await profile_manager.create_or_get_profile(
                    session_id=new_session_id,
                    email=create_request.email,
                    name=create_request.name,
                    language=create_request.language
                )

            return {
                "session_id": new_session_id,
                "message": "User switched successfully"
            }

        except Exception as e:
            logger.error(f"Failed to switch user: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to switch user")

    # ============================================================================
    # DATA MANAGEMENT
    # ============================================================================

    @router.get("/export")
    async def export_user_data(
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Export all user data (GDPR compliance).
        
        @param user_context: User context from middleware
        @return: Complete user data export
        @raises HTTPException: If user not found or export fails
        """
        if user_context.is_anonymous:
            raise HTTPException(status_code=401, detail="Profile required for export")

        try:
            data = await profile_manager.export_user_data(user_context.user_id)
            if not data:
                raise HTTPException(status_code=404, detail="User data not found")

            return data

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to export user data: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to export user data")

    @router.delete("/")
    async def delete_profile(
        hard_delete: bool = False,
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Delete user profile.
        
        @param hard_delete: Whether to hard delete (default: soft)
        @param user_context: User context from middleware
        @return: Success message
        @raises HTTPException: If user not found or deletion fails
        """
        if user_context.is_anonymous:
            raise HTTPException(status_code=401, detail="Profile required")

        try:
            success = await profile_manager.delete_profile(
                user_context.user_id, 
                hard_delete=hard_delete
            )
            
            if not success:
                raise HTTPException(status_code=404, detail="Profile not found")

            delete_type = "hard" if hard_delete else "soft"
            logger.info(
                f"Profile deleted ({delete_type}): {user_context.user_id}",
                extra={"user_id": user_context.user_id, "hard_delete": hard_delete}
            )

            return {"message": f"Profile {'permanently deleted' if hard_delete else 'deactivated'} successfully"}

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to delete profile: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to delete profile")

    return router
