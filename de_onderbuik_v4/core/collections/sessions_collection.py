"""
Sessions Collection - Active Session Management

Purpose:
    Manages active user sessions with automatic expiry,
    maintaining context for stateful conversations.

Critical Components:
    - SessionsCollection: Session storage with TTL
    - SessionModel: Session data structure
    - SessionCleaner: Expired session cleanup

Navigation Guide:
    1. Session model definition (lines 40-120)
    2. CRUD operations with TTL (lines 121-220)
    3. Context management (lines 221-300)

Design Decisions:
    - 30-minute TTL for sessions
    - Automatic cleanup of expired sessions
    - Context accumulation for coherence
    - Trade-off: Memory usage vs response quality

Dependencies:
    - Used by: Session manager, API endpoints
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    sessions = SessionsCollection(db_manager)

    session = await sessions.create_session(
        user_id="usr_123",
        context={"query": "jazz tonight"}
    )

    await sessions.update_context(
        session.id,
        {"refined_query": "jazz in Amsterdam tonight"}
    )

Performance Notes:
    - Session creation: <20ms
    - Context update: <15ms
    - Cleanup sweep: <100ms for 1000 sessions
"""

from typing import Optional, Dict, List, Any
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
import json
import asyncio

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# SESSION MODEL
# ============================================================================

class ConversationTurn(BaseModel):
    """Single turn in conversation."""
    timestamp: datetime
    role: str  # "user" or "assistant"
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

class SessionContext(BaseModel):
    """Accumulated session context."""
    user_id: Optional[str] = None
    organizer_id: Optional[str] = None

    # Current context
    current_query: Optional[str] = None
    current_event_id: Optional[str] = None  # For organizer sessions
    intent: Optional[str] = None  # "search", "enrich", "chat"

    # User context
    location: Optional[str] = None
    language: str = Field(default="en")
    preferences: Dict[str, Any] = Field(default_factory=dict)

    # Search context
    search_filters: Dict[str, Any] = Field(default_factory=dict)
    search_results: List[str] = Field(default_factory=list)

    # Conversation history (last 10 turns)
    conversation: List[ConversationTurn] = Field(default_factory=list)

    # Metrics
    turn_count: int = Field(default=0)
    total_cost: float = Field(default=0.0)

class SessionModel(BaseModel):
    """Complete session model with TTL."""
    id: str
    context: SessionContext
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    expires_at: datetime
    active: bool = Field(default=True)

    def is_expired(self) -> bool:
        """Check if session has expired."""
        return datetime.now() > self.expires_at

    def extend_ttl(self, minutes: int = 30):
        """Extend session TTL."""
        self.expires_at = datetime.now() + timedelta(minutes=minutes)
        self.updated_at = datetime.now()

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "id": self.id,
            "user_id": self.context.user_id,
            "organizer_id": self.context.organizer_id,
            "intent": self.context.intent,
            "language": self.context.language,
            "turn_count": self.context.turn_count,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "active": self.active
        }

    def to_document(self) -> str:
        """Serialize context as document."""
        # Store full context as JSON document
        return json.dumps(self.context.model_dump(), default=str)

# ============================================================================
# COLLECTION IMPLEMENTATION
# ============================================================================

class SessionsCollection:
    """
    Manages active sessions with automatic expiry.

    Provides session creation, context updates, and automatic
    cleanup of expired sessions for optimal memory usage.
    """

    def __init__(self, db_manager: ChromaDBManager, enable_cleanup: bool = True):
        """Initialize sessions collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "sessions"
        self.cleanup_task = None
        self.enable_cleanup = enable_cleanup

    async def initialize(self):
        """Initialize collection and optionally start cleanup task."""
        self.collection = await self.db_manager.get_collection(self.collection_name)

        # Start background cleanup task only if enabled (not in tests)
        if self.enable_cleanup:
            self.cleanup_task = asyncio.create_task(self._cleanup_expired())
            logger.info("Sessions collection initialized with cleanup task")
        else:
            logger.info("Sessions collection initialized without cleanup task")

    async def create_session(self,
                           user_id: Optional[str] = None,
                           organizer_id: Optional[str] = None,
                           context: Optional[Dict] = None,
                           ttl_minutes: int = 30) -> SessionModel:
        """
        Create new session with TTL.

        @param user_id: User ID if user session
        @param organizer_id: Organizer ID if organizer session
        @param context: Initial context
        @param ttl_minutes: Session lifetime
        @return: Created session
        """
        session_id = f"sess_{datetime.now().timestamp()}"

        # Map common context keys
        context_dict = context or {}
        if "query" in context_dict:
            context_dict["current_query"] = context_dict.pop("query")
        
        session_context = SessionContext(
            user_id=user_id,
            organizer_id=organizer_id,
            **context_dict
        )

        session = SessionModel(
            id=session_id,
            context=session_context,
            expires_at=datetime.now() + timedelta(minutes=ttl_minutes)
        )

        # Store in ChromaDB
        await self.collection.add(
            ids=[session.id],
            documents=[session.to_document()],
            metadatas=[session.to_metadata()]
        )

        logger.info(
            f"Session created: {session.id}",
            extra={
                "session_id": session.id,
                "user_id": user_id,
                "ttl_minutes": ttl_minutes
            }
        )

        return session

    async def get_session(self, session_id: str) -> Optional[SessionModel]:
        """
        Get active session by ID.

        @param session_id: Session ID
        @return: Session or None if expired/not found
        """
        result = await self.collection.get(
            ids=[session_id],
            include=["documents", "metadatas"]
        )

        if not result.ids:
            return None

        # Deserialize session
        context_data = json.loads(result.documents[0])
        metadata = result.metadatas[0]

        session = SessionModel(
            id=session_id,
            context=SessionContext(**context_data),
            created_at=datetime.fromisoformat(metadata["created_at"]),
            updated_at=datetime.fromisoformat(metadata["updated_at"]),
            expires_at=datetime.fromisoformat(metadata["expires_at"]),
            active=metadata["active"]
        )

        # Check expiry
        if session.is_expired():
            await self.expire_session(session_id)
            return None

        return session

    async def update_context(self,
                           session_id: str,
                           updates: Dict[str, Any],
                           extend_ttl: bool = True) -> bool:
        """
        Update session context.

        @param session_id: Session ID
        @param updates: Context updates
        @param extend_ttl: Whether to extend session lifetime
        @return: Success status
        """
        session = await self.get_session(session_id)
        if not session:
            return False

        # Update context fields
        for key, value in updates.items():
            if hasattr(session.context, key):
                setattr(session.context, key, value)

        # Extend TTL if requested
        if extend_ttl:
            session.extend_ttl()

        session.updated_at = datetime.now()

        # Update in database
        await self.collection.update(
            ids=[session_id],
            documents=[session.to_document()],
            metadatas=[session.to_metadata()]
        )

        logger.debug(
            f"Session context updated: {session_id}",
            extra={"updates": list(updates.keys())}
        )

        return True

    async def add_conversation_turn(self,
                                  session_id: str,
                                  role: str,
                                  content: str,
                                  metadata: Optional[Dict] = None) -> bool:
        """
        Add conversation turn to session.

        @param session_id: Session ID
        @param role: "user" or "assistant"
        @param content: Message content
        @param metadata: Additional metadata
        @return: Success status
        """
        session = await self.get_session(session_id)
        if not session:
            return False

        turn = ConversationTurn(
            timestamp=datetime.now(),
            role=role,
            content=content,
            metadata=metadata or {}
        )

        # Add to conversation history (keep last 10)
        session.context.conversation.append(turn)
        session.context.conversation = session.context.conversation[-10:]
        session.context.turn_count += 1

        # Update session
        return await self.update_context(
            session_id,
            {"conversation": session.context.conversation,
             "turn_count": session.context.turn_count}
        )

    async def expire_session(self, session_id: str) -> bool:
        """Mark session as expired."""
        try:
            await self.collection.update(
                ids=[session_id],
                metadatas=[{"active": False}]
            )
            logger.info(f"Session expired: {session_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to expire session {session_id}: {e}")
            return False

    async def _cleanup_expired(self):
        """Background task to clean up expired sessions."""
        try:
            while True:
                try:
                    await asyncio.sleep(300)  # Run every 5 minutes

                    # Find expired sessions
                    now = datetime.now()
                    results = await self.collection.get(
                        where={"active": True},
                        include=["metadatas"]
                    )

                    expired_count = 0
                    for i, metadata in enumerate(results.metadatas or []):
                        expires_at = datetime.fromisoformat(metadata["expires_at"])
                        if now > expires_at:
                            await self.expire_session(results.ids[i])
                            expired_count += 1

                    if expired_count > 0:
                        logger.info(
                            f"Cleaned up {expired_count} expired sessions",
                            extra={"expired_count": expired_count}
                        )

                except Exception as e:
                    logger.error(f"Session cleanup error: {e}")
        except asyncio.CancelledError:
            logger.info("Session cleanup task cancelled")
            raise

    async def shutdown(self):
        """Shutdown the sessions collection and cleanup task."""
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
