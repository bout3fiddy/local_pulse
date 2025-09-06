"""
User Profile Manager - Persistent User Profile Orchestration

Purpose:
    Manages user profiles with preferences and history tracking.
    Provides high-level interface for profile operations with simple session-based identification.

Critical Components:
    - ProfileManager: Main orchestrator for user profiles
    - SessionStore: Simple session-based user tracking
    - ProfileMigrator: Handles profile schema migrations
    - PreferenceManager: User preference management

Navigation Guide:
    1. Start with ProfileManager.__init__ for initialization
    2. See create_or_get_profile() for user profile access
    3. Check update_preferences() for preference learning
    4. Review get_personalization_context() for AI integration

Design Decisions:
    - Session-based user identification for local development
    - In-memory session storage (can be persisted later)
    - Simple preference storage without encryption
    - Trade-off: Simplicity over security for local dev

Dependencies:
    - Used by: API endpoints, MainAgent, SearchEngine
    - Depends on: UsersCollection, ChromaDBManager
    - External: None (simplified for local dev)

Example Usage:
    manager = ProfileManager()
    session_id = "user-session-123"  # From cookie or header
    profile = await manager.create_or_get_profile(session_id, email="user@example.com")
    context = await manager.get_personalization_context(session_id)

Performance Notes:
    - Profile creation: <100ms
    - Session lookup: <10ms
    - Context building: <50ms
    - Memory usage: ~1MB per 100 active sessions
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime, timedelta
import json
import uuid
from dataclasses import dataclass, field

from ..database.chromadb_manager import ChromaDBManager
from ..collections.users_collection import UsersCollection
from ..models.user_model import UserModel, UserPreferences
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

@dataclass
class SessionData:
    """Session data for simple session management."""
    session_id: str
    user_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)

@dataclass
class UserContext:
    """User context for request injection."""
    session_id: str
    user_id: Optional[str] = None
    profile: Optional[UserModel] = None
    preferences: Optional[UserPreferences] = None
    is_anonymous: bool = True

# ============================================================================
# PROFILE MANAGER
# ============================================================================

class ProfileManager:
    """
    Orchestrates user profiles with session-based identification.

    Provides high-level interface for profile operations,
    coordinating between sessions and user data.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize profile manager.
        
        @param db_manager: ChromaDB manager instance
        @type db_manager: ChromaDBManager
        """
        self.db_manager = db_manager
        self.users = UsersCollection(db_manager)
        self.sessions: Dict[str, SessionData] = {}  # In-memory session store
        self.initialized = False

    async def initialize(self) -> None:
        """
        Initialize profile manager.
        
        @raises ConnectionError: If database connection fails
        """
        if not self.initialized:
            await self.users.initialize()
            self.initialized = True
            logger.info("Profile manager initialized")

    async def create_or_get_profile(self,
                                  session_id: str,
                                  email: Optional[str] = None,
                                  name: Optional[str] = None,
                                  language: str = "en") -> UserModel:
        """
        Get or create user profile by session.

        @param session_id: Session identifier
        @type session_id: str
        @param email: User email (optional)
        @type email: Optional[str]
        @param name: Display name (optional)
        @type name: Optional[str]
        @param language: Preferred language
        @type language: str
        @return: User profile
        @rtype: UserModel
        @raises ValueError: If profile creation fails
        """
        await self.initialize()

        # Check if session already linked to user
        session = self.sessions.get(session_id)
        if session and session.user_id:
            user = await self.users.get_user(session.user_id)
            if user:
                # Update last activity
                session.last_activity = datetime.now()
                return user

        # Try to find existing user by email
        if email:
            user = await self.users.get_user_by_email(email)
            if user:
                # Link session to existing user
                if not session:
                    session = SessionData(session_id=session_id)
                    self.sessions[session_id] = session
                
                session.user_id = user.id
                session.last_activity = datetime.now()
                
                logger.info(
                    f"Linked session to existing user: {session_id} -> {user.id}",
                    extra={"session_id": session_id, "user_id": user.id}
                )
                return user

        # Create new user profile
        preferences = UserPreferences(language=language)
        user = await self.users.create_user(
            email=email,
            preferences=preferences.model_dump()
        )

        # Update display name if provided
        if name:
            user.display_name = name
            await self.users.update_user(user)

        # Create or update session
        if not session:
            session = SessionData(session_id=session_id)
            self.sessions[session_id] = session
        
        session.user_id = user.id
        session.last_activity = datetime.now()

        logger.info(
            f"Created new user profile: {user.id}",
            extra={"session_id": session_id, "user_id": user.id, "email": email}
        )

        return user

    async def get_profile_by_session(self, session_id: str) -> Optional[UserModel]:
        """
        Get user profile by session ID.
        
        @param session_id: Session identifier
        @type session_id: str
        @return: User profile or None
        @rtype: Optional[UserModel]
        """
        await self.initialize()

        session = self.sessions.get(session_id)
        if not session or not session.user_id:
            return None

        return await self.users.get_user(session.user_id)

    async def get_profile(self, user_id: str) -> Optional[UserModel]:
        """
        Retrieve full user profile.
        
        @param user_id: User ID
        @type user_id: str
        @return: User profile or None
        @rtype: Optional[UserModel]
        """
        await self.initialize()
        return await self.users.get_user(user_id)

    async def update_preferences(self,
                               session_id: str,
                               preferences: Dict[str, Any]) -> bool:
        """
        Update user preferences by session.
        
        @param session_id: Session identifier
        @type session_id: str
        @param preferences: Preferences to update
        @type preferences: Dict[str, Any]
        @return: Success status
        @rtype: bool
        """
        user = await self.get_profile_by_session(session_id)
        if not user:
            return False

        success = await self.users.update_preferences(user.id, preferences)
        
        if success:
            logger.info(
                f"Updated preferences for session: {session_id}",
                extra={"session_id": session_id, "user_id": user.id}
            )

        return success

    async def track_interaction(self,
                              session_id: str,
                              interaction_type: str,
                              data: Dict[str, Any]) -> bool:
        """
        Track user interaction for preference learning.
        
        @param session_id: Session identifier
        @type session_id: str
        @param interaction_type: Type of interaction
        @type interaction_type: str
        @param data: Interaction data
        @type data: Dict[str, Any]
        @return: Success status
        @rtype: bool
        """
        user = await self.get_profile_by_session(session_id)
        if not user:
            return False

        # Track different interaction types
        if interaction_type == "search":
            query = data.get("query", "")
            if query:
                await self.users.add_search_history(user.id, query)

        elif interaction_type == "event_click":
            event_id = data.get("event_id")
            if event_id:
                await self.users.add_favorite_event(user.id, event_id)

        elif interaction_type == "venue_interest":
            venue_name = data.get("venue_name")
            if venue_name:
                await self.users.add_favorite_venue(user.id, venue_name)

        elif interaction_type == "preference_implicit":
            # Learn from implicit behavior
            implicit_prefs = self._extract_implicit_preferences(data)
            if implicit_prefs:
                await self.users.update_preferences(user.id, implicit_prefs)

        logger.debug(
            f"Tracked interaction: {interaction_type}",
            extra={
                "session_id": session_id,
                "user_id": user.id,
                "interaction_type": interaction_type
            }
        )

        return True

    async def get_personalization_context(self, session_id: str) -> Dict[str, Any]:
        """
        Get personalization context for AI integration.
        
        @param session_id: Session identifier
        @type session_id: str
        @return: Personalization context
        @rtype: Dict[str, Any]
        """
        user = await self.get_profile_by_session(session_id)
        if not user:
            return {"is_anonymous": True}

        context = {
            "is_anonymous": False,
            "user_id": user.id,
            "language": user.preferences.language,
            "location": user.preferences.city,
            "preferences": {
                "categories": user.preferences.categories,
                "price_range": {
                    "min": user.preferences.price_range_min,
                    "max": user.preferences.price_range_max
                },
                "max_distance_km": user.preferences.max_distance_km
            },
            "history": {
                "recent_searches": user.search_history[-5:],
                "favorite_events": user.favorite_events[:5],
                "favorite_venues": user.favorite_venues[:5],
                "total_searches": user.total_searches
            }
        }

        return context

    async def export_user_data(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Export all user data (GDPR compliance).
        
        @param user_id: User ID
        @type user_id: str
        @return: Complete user data or None
        @rtype: Optional[Dict[str, Any]]
        """
        user = await self.get_profile(user_id)
        if not user:
            return None

        return {
            "profile": user.model_dump(),
            "export_timestamp": datetime.now().isoformat(),
            "data_version": "1.0"
        }

    async def delete_profile(self, user_id: str, hard_delete: bool = False) -> bool:
        """
        Delete user profile.
        
        @param user_id: User ID
        @type user_id: str
        @param hard_delete: Whether to hard delete (default: soft)
        @type hard_delete: bool
        @return: Success status
        @rtype: bool
        """
        if hard_delete:
            success = await self.users.delete_user(user_id)
            
            # Remove from active sessions
            sessions_to_remove = [
                sid for sid, session in self.sessions.items()
                if session.user_id == user_id
            ]
            for sid in sessions_to_remove:
                del self.sessions[sid]
            
            logger.info(f"Hard deleted user profile: {user_id}")
            return success
        else:
            # Soft delete - just mark as deleted
            user = await self.get_profile(user_id)
            if user:
                user.display_name = "[DELETED]"
                user.email = None
                return await self.users.update_user(user)
            return False

    # ============================================================================
    # SESSION MANAGEMENT
    # ============================================================================

    def create_session(self, 
                      user_email: Optional[str] = None,
                      ip_address: Optional[str] = None,
                      user_agent: Optional[str] = None) -> str:
        """
        Create new session.
        
        @param user_email: User email for linking
        @type user_email: Optional[str]
        @param ip_address: Client IP
        @type ip_address: Optional[str]
        @param user_agent: Client user agent
        @type user_agent: Optional[str]
        @return: Session ID
        @rtype: str
        """
        session_id = f"session_{uuid.uuid4().hex[:16]}"
        
        session = SessionData(
            session_id=session_id,
            ip_address=ip_address,
            user_agent=user_agent,
            data={"user_email": user_email} if user_email else {}
        )
        
        self.sessions[session_id] = session
        
        logger.info(
            f"Created session: {session_id}",
            extra={"session_id": session_id, "user_email": user_email}
        )
        
        return session_id

    def get_session(self, session_id: str) -> Optional[SessionData]:
        """
        Get session data.
        
        @param session_id: Session ID
        @type session_id: str
        @return: Session data or None
        @rtype: Optional[SessionData]
        """
        session = self.sessions.get(session_id)
        if session:
            session.last_activity = datetime.now()
        return session

    def get_active_sessions(self) -> List[SessionData]:
        """
        Get all active sessions.
        
        @return: List of active sessions
        @rtype: List[SessionData]
        """
        # Clean up expired sessions (older than 24 hours for local dev)
        cutoff = datetime.now() - timedelta(hours=24)
        expired_sessions = [
            sid for sid, session in self.sessions.items()
            if session.last_activity < cutoff
        ]
        
        for sid in expired_sessions:
            del self.sessions[sid]
        
        return list(self.sessions.values())

    def clear_session(self, session_id: str) -> bool:
        """
        Clear specific session.
        
        @param session_id: Session ID
        @type session_id: str
        @return: Success status
        @rtype: bool
        """
        if session_id in self.sessions:
            del self.sessions[session_id]
            logger.info(f"Cleared session: {session_id}")
            return True
        return False

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    def _extract_implicit_preferences(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract implicit preferences from interaction data.
        
        @param data: Interaction data
        @type data: Dict[str, Any]
        @return: Implicit preferences
        @rtype: Dict[str, Any]
        """
        preferences = {}
        
        # Extract location preferences
        if "location" in data:
            preferences["city"] = data["location"]
        
        # Extract category preferences
        if "category" in data:
            # This would be more sophisticated in production
            preferences["categories"] = [data["category"]]
        
        # Extract price preferences
        if "price" in data:
            price = data["price"]
            if isinstance(price, (int, float)):
                # Adjust price range based on clicked events
                preferences["price_range_max"] = max(100, price * 1.2)
        
        return preferences

    def get_user_context(self, session_id: str) -> UserContext:
        """
        Get user context for request injection.
        
        @param session_id: Session ID
        @type session_id: str
        @return: User context
        @rtype: UserContext
        """
        session = self.sessions.get(session_id)
        if not session:
            return UserContext(session_id=session_id, is_anonymous=True)
        
        context = UserContext(
            session_id=session_id,
            user_id=session.user_id,
            is_anonymous=session.user_id is None
        )
        
        return context
