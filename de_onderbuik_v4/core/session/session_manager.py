# core/session/session_manager.py

"""
Redis-backed session management for event organizers.
Provides distributed session storage for horizontal scaling.

Purpose: Manage event organizer sessions across multiple instances
Critical Components: Session creation, retrieval, chat context management
Navigation: create_session -> add_messages -> get_session
Design Decisions: Sessions expire after 24 hours, auto-extend on activity
Dependencies: Redis operations, UUID generation
Example Usage:
    manager = SessionManager(redis_ops)
    session = await manager.create_session("organizer_123")
"""

import uuid
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import logging

from core.state.redis_operations import RedisOperations

logger = logging.getLogger(__name__)

@dataclass
class SessionData:
    """Session data structure for event organizers."""
    session_id: str
    organizer_id: str
    event_id: Optional[str] = None
    chat_context: List[Dict[str, str]] = None
    extracted_data: Optional[Dict[str, Any]] = None
    created_at: datetime = None
    expires_at: datetime = None
    
    def __post_init__(self):
        if self.chat_context is None:
            self.chat_context = []
        if self.created_at is None:
            self.created_at = datetime.now()
        if self.expires_at is None:
            self.expires_at = datetime.now() + timedelta(hours=24)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage."""
        data = asdict(self)
        data['created_at'] = data['created_at'].isoformat()
        data['expires_at'] = data['expires_at'].isoformat()
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SessionData':
        """Create SessionData from dictionary."""
        data['created_at'] = datetime.fromisoformat(data['created_at'])
        data['expires_at'] = datetime.fromisoformat(data['expires_at'])
        return cls(**data)
    
    def is_expired(self) -> bool:
        """Check if session is expired."""
        return datetime.now() > self.expires_at
    
    def extend(self, hours: int = 24):
        """Extend session expiration."""
        self.expires_at = datetime.now() + timedelta(hours=hours)

class SessionManager:
    """
    Manages event organizer sessions with Redis backend.
    Provides stateless session management for horizontal scaling.
    """
    
    def __init__(self, redis_ops: RedisOperations, ttl: int = 86400):
        self.redis_ops = redis_ops
        self.ttl = ttl  # 24 hours default
    
    async def create_session(
        self,
        organizer_id: str,
        event_id: Optional[str] = None,
        correlation_id: str = ""
    ) -> SessionData:
        """Create new session for event organizer."""
        
        session_id = str(uuid.uuid4())
        session = SessionData(
            session_id=session_id,
            organizer_id=organizer_id,
            event_id=event_id
        )
        
        # Store session
        success = await self.redis_ops.set(
            f"session:{session_id}",
            session.to_dict(),
            self.ttl,
            correlation_id
        )
        
        if not success:
            raise Exception("Failed to create session")
        
        # Store organizer mapping
        await self.redis_ops.set(
            f"organizer:{organizer_id}",
            session_id,
            self.ttl,
            correlation_id
        )
        
        logger.info(
            f"Session created: {session_id}",
            extra={"correlation_id": correlation_id}
        )
        
        return session
    
    async def get_session(
        self,
        session_id: str,
        correlation_id: str = ""
    ) -> Optional[SessionData]:
        """Get session by ID."""
        
        data = await self.redis_ops.get(f"session:{session_id}", correlation_id)
        
        if not data:
            return None
        
        session = SessionData.from_dict(data)
        
        if session.is_expired():
            await self.delete_session(session_id, correlation_id)
            return None
        
        return session
    
    async def add_chat_message(
        self,
        session_id: str,
        role: str,
        content: str,
        correlation_id: str = ""
    ) -> bool:
        """Add chat message to session context."""
        
        session = await self.get_session(session_id, correlation_id)
        
        if not session:
            return False
        
        session.chat_context.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().isoformat()
        })
        
        # Extend session on activity
        session.extend()
        
        return await self.redis_ops.set(
            f"session:{session_id}",
            session.to_dict(),
            self.ttl,
            correlation_id
        )
    
    async def delete_session(
        self,
        session_id: str,
        correlation_id: str = ""
    ) -> bool:
        """Delete session and cleanup mappings."""
        
        session = await self.get_session(session_id, correlation_id)
        
        if session:
            await self.redis_ops.delete(f"organizer:{session.organizer_id}", correlation_id)
        
        return await self.redis_ops.delete(f"session:{session_id}", correlation_id)
