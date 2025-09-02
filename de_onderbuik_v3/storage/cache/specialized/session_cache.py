"""
Session and user cache aligned with Firestore schema for De Onderbuik v3.

This module provides specialized caching for user sessions and preferences
following the Firestore schema definitions.

Key Features:
- User preference context caching
- Session context caching
- Natural language storage (not structured data)
- TTL management for sessions
- Schema-compliant data structures

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from dataclasses import dataclass

import structlog

from ..tier_manager import CacheTierManager
from ..key_generator import get_key_generator

logger = structlog.get_logger(__name__)


@dataclass
class UserProfile:
    """
    User profile data as per Firestore 'users' collection.
    """
    uid: str  # Firebase UID
    email: str
    created_at: datetime
    preferences_context: Optional[str] = None  # Natural language preferences!
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        result = {
            "uid": self.uid,
            "email": self.email,
            "created_at": self.created_at
        }
        if self.preferences_context:
            result["preferences_context"] = self.preferences_context
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'UserProfile':
        """Create from Firestore document."""
        return cls(
            uid=data["uid"],
            email=data["email"],
            created_at=data.get("created_at", datetime.now()),
            preferences_context=data.get("preferences_context")
        )


@dataclass
class SessionData:
    """
    Session data as per Firestore 'sessions' collection.
    """
    session_id: str
    user_id: str
    started_at: datetime
    last_activity: datetime
    session_context: Optional[str] = None  # Natural language context!
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to Firestore-compatible dictionary."""
        result = {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "started_at": self.started_at,
            "last_activity": self.last_activity
        }
        if self.session_context:
            result["session_context"] = self.session_context
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SessionData':
        """Create from Firestore document."""
        return cls(
            session_id=data["session_id"],
            user_id=data["user_id"],
            started_at=data.get("started_at", datetime.now()),
            last_activity=data.get("last_activity", datetime.now()),
            session_context=data.get("session_context")
        )


class SessionCache:
    """
    Cache for user sessions and profiles following Firestore schema.
    
    This cache provides efficient access to session data while maintaining
    schema compliance with the Firestore collections.
    """
    
    def __init__(self, cache_manager: Optional[CacheTierManager] = None):
        """
        Initialize session cache.
        
        @param cache_manager: Cache tier manager instance
        @type cache_manager: Optional[CacheTierManager]
        """
        self.cache = cache_manager or CacheTierManager()
        self.key_generator = get_key_generator()
        
        # TTL settings
        self.session_ttl = 1800  # 30 minutes for sessions
        self.user_ttl = 3600  # 1 hour for user profiles
        
        self.logger = logger.bind(
            service="session_cache",
            session_ttl_minutes=self.session_ttl // 60,
            user_ttl_minutes=self.user_ttl // 60
        )
    
    async def get_session(self, session_id: str) -> Optional[SessionData]:
        """
        Get session data from cache.
        
        @param session_id: Session ID
        @type session_id: str
        @return: Session data if cached
        @rtype: Optional[SessionData]
        """
        try:
            key = f"v1:sessions:{session_id}"
            cached = await self.cache.get(key)
            
            if cached:
                self.logger.debug(
                    "Session cache hit",
                    session_id=session_id
                )
                return SessionData.from_dict(cached)
            
            self.logger.debug(
                "Session cache miss",
                session_id=session_id
            )
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get session from cache",
                session_id=session_id,
                error=str(e)
            )
            return None
    
    async def store_session(self, session: SessionData):
        """
        Store session data in cache.
        
        @param session: Session data to cache
        @type session: SessionData
        """
        try:
            key = f"v1:sessions:{session.session_id}"
            
            await self.cache.set(
                key,
                session.to_dict(),
                ttl=self.session_ttl
            )
            
            self.logger.info(
                "Session cached",
                session_id=session.session_id,
                user_id=session.user_id,
                ttl_minutes=self.session_ttl // 60
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache session",
                session_id=session.session_id,
                error=str(e)
            )
    
    async def update_session_context(self, 
                                    session_id: str, 
                                    new_context: str):
        """
        Update session context in cache.
        
        @param session_id: Session ID
        @type session_id: str
        @param new_context: New session context (natural language)
        @type new_context: str
        """
        try:
            session = await self.get_session(session_id)
            
            if session:
                session.session_context = new_context
                session.last_activity = datetime.now()
                await self.store_session(session)
                
                self.logger.info(
                    "Updated session context",
                    session_id=session_id,
                    context_length=len(new_context)
                )
            
        except Exception as e:
            self.logger.error(
                "Failed to update session context",
                session_id=session_id,
                error=str(e)
            )
    
    async def extend_session(self, session_id: str):
        """
        Extend session TTL on activity.
        
        @param session_id: Session ID to extend
        @type session_id: str
        """
        try:
            session = await self.get_session(session_id)
            
            if session:
                session.last_activity = datetime.now()
                await self.store_session(session)
                
                self.logger.debug(
                    "Extended session TTL",
                    session_id=session_id
                )
            
        except Exception as e:
            self.logger.error(
                "Failed to extend session",
                session_id=session_id,
                error=str(e)
            )
    
    async def get_user(self, user_id: str) -> Optional[UserProfile]:
        """
        Get user profile from cache.
        
        @param user_id: User ID (Firebase UID)
        @type user_id: str
        @return: User profile if cached
        @rtype: Optional[UserProfile]
        """
        try:
            key = f"v1:users:{user_id}"
            cached = await self.cache.get(key)
            
            if cached:
                self.logger.debug(
                    "User cache hit",
                    user_id=user_id
                )
                return UserProfile.from_dict(cached)
            
            self.logger.debug(
                "User cache miss",
                user_id=user_id
            )
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to get user from cache",
                user_id=user_id,
                error=str(e)
            )
            return None
    
    async def store_user(self, user: UserProfile):
        """
        Store user profile in cache.
        
        @param user: User profile to cache
        @type user: UserProfile
        """
        try:
            key = f"v1:users:{user.uid}"
            
            await self.cache.set(
                key,
                user.to_dict(),
                ttl=self.user_ttl
            )
            
            self.logger.info(
                "User profile cached",
                user_id=user.uid,
                has_preferences=bool(user.preferences_context),
                ttl_minutes=self.user_ttl // 60
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to cache user profile",
                user_id=user.uid,
                error=str(e)
            )
    
    async def update_user_preferences(self, 
                                     user_id: str, 
                                     preferences_context: str):
        """
        Update user preferences context in cache.
        
        @param user_id: User ID
        @type user_id: str
        @param preferences_context: Natural language preferences
        @type preferences_context: str
        """
        try:
            user = await self.get_user(user_id)
            
            if user:
                user.preferences_context = preferences_context
                await self.store_user(user)
                
                self.logger.info(
                    "Updated user preferences",
                    user_id=user_id,
                    preferences_length=len(preferences_context)
                )
            
        except Exception as e:
            self.logger.error(
                "Failed to update user preferences",
                user_id=user_id,
                error=str(e)
            )
    
    async def invalidate_session(self, session_id: str):
        """
        Invalidate a session (logout).
        
        @param session_id: Session ID to invalidate
        @type session_id: str
        """
        try:
            key = f"v1:sessions:{session_id}"
            
            # Remove from all cache tiers
            if key in self.cache.memory_cache:
                del self.cache.memory_cache[key]
            
            await self.cache.redis_cache.delete(key)
            
            self.logger.info(
                "Session invalidated",
                session_id=session_id
            )
            
        except Exception as e:
            self.logger.error(
                "Failed to invalidate session",
                session_id=session_id,
                error=str(e)
            )
    
    async def get_user_sessions(self, user_id: str) -> List[str]:
        """
        Get all active sessions for a user.
        
        @param user_id: User ID
        @type user_id: str
        @return: List of session IDs
        @rtype: List[str]
        """
        try:
            # This would need to maintain a user->sessions index
            # For now, return empty list
            self.logger.debug(
                "Getting user sessions",
                user_id=user_id
            )
            
            # In production, this would:
            # 1. Query an index of user_id -> session_ids
            # 2. Return active sessions
            
            return []
            
        except Exception as e:
            self.logger.error(
                "Failed to get user sessions",
                user_id=user_id,
                error=str(e)
            )
            return []
    
    async def cleanup_inactive_sessions(self, inactive_minutes: int = 30):
        """
        Clean up inactive sessions.
        
        @param inactive_minutes: Minutes of inactivity before cleanup
        @type inactive_minutes: int
        """
        try:
            # This would scan for inactive sessions
            # For now, just log the intent
            self.logger.info(
                "Cleaning up inactive sessions",
                inactive_minutes=inactive_minutes
            )
            
            # In production, this would:
            # 1. Scan session keys with pattern matching
            # 2. Check last_activity timestamps
            # 3. Remove inactive sessions
            
        except Exception as e:
            self.logger.error(
                "Failed to cleanup inactive sessions",
                error=str(e)
            )
