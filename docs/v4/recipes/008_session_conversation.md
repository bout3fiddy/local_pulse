# Recipe 008: Session & Conversation Management

## Overview

**Purpose**: Implement session tracking and conversation history to enable contextual interactions and the collaborative enhancement flow that is core to De Onderbuik v4.

**Key Innovation**: Stateful conversations with automatic context preservation, enabling natural multi-turn interactions for both Event Seekers and Organizers.

## Architecture Context

From ARCHITECTURE_SUMMARY.md:

- Sessions maintain active user context (30-minute TTL)
- Conversations store full chat history with semantic search
- Context flows through Main Agent for coherent responses
- Enables the collaborative enhancement loop

## Prerequisites

- Recipe 006 (ChromaDB Foundation) completed
- Recipe 007 (Core Collections) completed

## Location

Create these files:

```
de_onderbuik_v4/
├── core/
│   ├── collections/
│   │   ├── sessions_collection.py       # Session storage (200 lines)
│   │   └── conversations_collection.py  # Chat history (250 lines)
│   ├── session/
│   │   ├── __init__.py
│   │   ├── session_manager.py          # Session orchestration (250 lines)
│   │   └── context_builder.py          # Context assembly (200 lines)
```

## Implementation Instructions

### Step 1: Implement Sessions Collection

Create `core/collections/sessions_collection.py`:

```python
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
        return json.dumps(self.context.dict(), default=str)

# ============================================================================
# COLLECTION IMPLEMENTATION
# ============================================================================

class SessionsCollection:
    """
    Manages active sessions with automatic expiry.

    Provides session creation, context updates, and automatic
    cleanup of expired sessions for optimal memory usage.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize sessions collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "sessions"
        self.cleanup_task = None

    async def initialize(self):
        """Initialize collection and start cleanup task."""
        self.collection = await self.db_manager.get_collection(self.collection_name)

        # Start background cleanup task
        self.cleanup_task = asyncio.create_task(self._cleanup_expired())

        logger.info("Sessions collection initialized with cleanup task")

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

        session_context = SessionContext(
            user_id=user_id,
            organizer_id=organizer_id,
            **(context or {})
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
```

### Step 2: Implement Conversations Collection

Create `core/collections/conversations_collection.py`:

```python
"""
Conversations Collection - Chat History Management

Purpose:
    Stores complete conversation histories with semantic search
    for context retrieval and conversation analysis.

Critical Components:
    - ConversationsCollection: Chat history storage
    - ConversationModel: Full conversation structure
    - SimilaritySearcher: Find related conversations

Navigation Guide:
    1. Conversation model (lines 40-120)
    2. Storage and retrieval (lines 121-220)
    3. Semantic search (lines 221-300)

Design Decisions:
    - Full history preservation for analysis
    - Semantic search for similar conversations
    - Conversation summaries for quick context
    - Trade-off: Storage vs complete history

Dependencies:
    - Used by: Session manager, analytics
    - Depends on: ChromaDB with embeddings
    - External: None

Example Usage:
    conversations = ConversationsCollection(db_manager)

    conv_id = await conversations.save_conversation(
        session_id="sess_123",
        turns=[...],
        summary="User searched for jazz events"
    )

    similar = await conversations.find_similar("looking for concerts")

Performance Notes:
    - Save conversation: 50-100ms
    - Semantic search: 100-200ms
    - Retrieval by ID: <20ms
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# CONVERSATION MODEL
# ============================================================================

class Message(BaseModel):
    """Single message in conversation."""
    timestamp: datetime
    role: str  # "user", "assistant", "system"
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    cost: float = Field(default=0.0)

class ConversationModel(BaseModel):
    """Complete conversation with metadata."""
    id: str
    session_id: str
    user_id: Optional[str] = None
    organizer_id: Optional[str] = None

    # Conversation data
    messages: List[Message]
    summary: Optional[str] = None

    # Metadata
    started_at: datetime
    ended_at: datetime
    total_turns: int
    total_cost: float = Field(default=0.0)

    # Classification
    intent: Optional[str] = None  # Primary intent
    outcome: Optional[str] = None  # "completed", "abandoned", etc.
    satisfaction_score: Optional[float] = None

    # Extracted entities
    entities: Dict[str, List[str]] = Field(default_factory=dict)
    # e.g., {"events": ["evt_123"], "venues": ["Paradiso"]}

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "organizer_id": self.organizer_id,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat(),
            "total_turns": self.total_turns,
            "total_cost": self.total_cost,
            "intent": self.intent,
            "outcome": self.outcome,
            "satisfaction_score": self.satisfaction_score
        }

    def to_document(self) -> str:
        """Generate searchable document."""
        # Concatenate all messages for semantic search
        parts = []

        if self.summary:
            parts.append(f"Summary: {self.summary}")

        for msg in self.messages:
            if msg.role == "user":
                parts.append(f"User: {msg.content}")
            elif msg.role == "assistant":
                parts.append(f"Assistant: {msg.content}")

        # Add entities for searchability
        for entity_type, values in self.entities.items():
            parts.append(f"{entity_type}: {', '.join(values)}")

        return "\n".join(parts)

# ============================================================================
# COLLECTION IMPLEMENTATION
# ============================================================================

class ConversationsCollection:
    """
    Manages conversation history with semantic search.

    Stores complete conversations for analysis, learning,
    and context retrieval in future interactions.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize conversations collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "conversations"

    async def initialize(self):
        """Initialize collection with embeddings."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Conversations collection initialized")

    async def save_conversation(self,
                              session_id: str,
                              messages: List[Dict],
                              summary: Optional[str] = None,
                              metadata: Optional[Dict] = None) -> str:
        """
        Save complete conversation.

        @param session_id: Source session ID
        @param messages: List of message dictionaries
        @param summary: Conversation summary
        @param metadata: Additional metadata
        @return: Conversation ID
        """
        conv_id = f"conv_{datetime.now().timestamp()}"

        # Convert messages
        msg_objects = [
            Message(
                timestamp=datetime.fromisoformat(m["timestamp"])
                        if isinstance(m["timestamp"], str)
                        else m["timestamp"],
                role=m["role"],
                content=m["content"],
                metadata=m.get("metadata", {}),
                cost=m.get("cost", 0.0)
            )
            for m in messages
        ]

        # Calculate totals
        total_cost = sum(m.cost for m in msg_objects)

        conversation = ConversationModel(
            id=conv_id,
            session_id=session_id,
            messages=msg_objects,
            summary=summary,
            started_at=msg_objects[0].timestamp if msg_objects else datetime.now(),
            ended_at=msg_objects[-1].timestamp if msg_objects else datetime.now(),
            total_turns=len([m for m in msg_objects if m.role == "user"]),
            total_cost=total_cost,
            **(metadata or {})
        )

        # Store with embeddings for semantic search
        await self.collection.add(
            ids=[conversation.id],
            documents=[conversation.to_document()],
            metadatas=[conversation.to_metadata()]
        )

        logger.info(
            f"Conversation saved: {conv_id}",
            extra={
                "conversation_id": conv_id,
                "session_id": session_id,
                "turns": conversation.total_turns,
                "cost": total_cost
            }
        )

        return conv_id

    async def get_conversation(self, conversation_id: str) -> Optional[ConversationModel]:
        """Get conversation by ID."""
        result = await self.collection.get(
            ids=[conversation_id],
            include=["documents", "metadatas"]
        )

        if not result.ids:
            return None

        # Reconstruct from stored data
        # (Implementation details...)

        return conversation

    async def find_similar(self,
                         query: str,
                         limit: int = 5,
                         user_id: Optional[str] = None) -> List[ConversationModel]:
        """
        Find similar conversations using semantic search.

        @param query: Search query
        @param limit: Maximum results
        @param user_id: Filter by user
        @return: Similar conversations
        """
        where_clause = {}
        if user_id:
            where_clause["user_id"] = user_id

        results = await self.collection.query(
            query_texts=[query],
            n_results=limit,
            where=where_clause if where_clause else None,
            include=["metadatas", "documents", "distances"]
        )

        conversations = []
        if results.ids and results.ids[0]:
            for i in range(len(results.ids[0])):
                # Reconstruct conversation
                # (Implementation details...)
                conversations.append(conv)

        logger.info(
            f"Found {len(conversations)} similar conversations",
            extra={
                "query": query,
                "user_id": user_id,
                "results": len(conversations)
            }
        )

        return conversations

    async def get_user_history(self,
                              user_id: str,
                              limit: int = 10) -> List[ConversationModel]:
        """Get user's conversation history."""
        results = await self.collection.get(
            where={"user_id": user_id},
            limit=limit,
            include=["metadatas", "documents"]
        )

        # Convert to models
        conversations = []
        # (Implementation details...)

        return conversations
```

### Step 3: Implement Session Manager

Create `core/session/session_manager.py`:

```python
"""
Session Manager - Orchestrates Session and Context

Purpose:
    High-level session management coordinating sessions,
    conversations, and context building for coherent interactions.

Critical Components:
    - SessionManager: Main orchestration class
    - ContextAccumulator: Builds comprehensive context
    - ConversationTracker: Manages conversation flow

Navigation Guide:
    1. Session lifecycle management (lines 50-150)
    2. Context accumulation (lines 151-250)
    3. Conversation tracking (lines 251-350)

Design Decisions:
    - Single entry point for all session operations
    - Automatic context enrichment
    - Conversation persistence on completion
    - Trade-off: Latency vs context richness

Dependencies:
    - Used by: API endpoints, Main Agent
    - Depends on: Sessions/Conversations collections
    - External: None

Example Usage:
    manager = SessionManager(db_manager)

    session = await manager.create_or_get_session(
        session_id=existing_id,
        user_id=user_id
    )

    await manager.add_turn(
        session.id,
        role="user",
        content="Find jazz events"
    )

Performance Notes:
    - Session creation: <50ms
    - Context building: <100ms
    - Turn processing: <30ms
"""

from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime
import json

from ..database.chromadb_manager import ChromaDBManager
from ..collections.sessions_collection import SessionsCollection, SessionModel
from ..collections.conversations_collection import ConversationsCollection
from ..collections.users_collection import UsersCollection
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# SESSION MANAGER
# ============================================================================

class SessionManager:
    """
    Orchestrates session management and context building.

    Provides high-level interface for session operations,
    coordinating between sessions, conversations, and users.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize manager with collections."""
        self.db_manager = db_manager
        self.sessions = SessionsCollection(db_manager)
        self.conversations = ConversationsCollection(db_manager)
        self.users = UsersCollection(db_manager)
        self.initialized = False

    async def initialize(self):
        """Initialize all collections."""
        if not self.initialized:
            await self.sessions.initialize()
            await self.conversations.initialize()
            await self.users.initialize()
            self.initialized = True
            logger.info("Session manager initialized")

    async def create_or_get_session(self,
                                   session_id: Optional[str] = None,
                                   user_id: Optional[str] = None,
                                   organizer_id: Optional[str] = None) -> SessionModel:
        """
        Create new or get existing session.

        @param session_id: Existing session ID
        @param user_id: User ID for new session
        @param organizer_id: Organizer ID for new session
        @return: Session model
        """
        await self.initialize()

        # Try to get existing session
        if session_id:
            session = await self.sessions.get_session(session_id)
            if session:
                # Extend TTL on access
                session.extend_ttl()
                await self.sessions.update_context(
                    session_id,
                    {"updated_at": session.updated_at}
                )
                return session

        # Load user preferences if user_id provided
        initial_context = {}
        if user_id:
            user = await self.users.get_user(user_id)
            if user:
                initial_context = {
                    "language": user.preferences.language,
                    "preferences": user.preferences.dict(),
                    "location": user.preferences.city
                }

        # Create new session
        session = await self.sessions.create_session(
            user_id=user_id,
            organizer_id=organizer_id,
            context=initial_context
        )

        logger.info(
            f"Session created/retrieved: {session.id}",
            extra={
                "session_id": session.id,
                "user_id": user_id,
                "new": session_id is None
            }
        )

        return session

    async def add_turn(self,
                      session_id: str,
                      role: str,
                      content: str,
                      metadata: Optional[Dict] = None) -> bool:
        """
        Add conversation turn to session.

        @param session_id: Session ID
        @param role: Message role
        @param content: Message content
        @param metadata: Additional metadata
        @return: Success status
        """
        success = await self.sessions.add_conversation_turn(
            session_id,
            role,
            content,
            metadata
        )

        # Update user activity if user session
        if success:
            session = await self.sessions.get_session(session_id)
            if session and session.context.user_id:
                await self.users.add_search_history(
                    session.context.user_id,
                    content if role == "user" else None
                )

        return success

    async def update_context(self,
                           session_id: str,
                           updates: Dict[str, Any]) -> bool:
        """
        Update session context.

        @param session_id: Session ID
        @param updates: Context updates
        @return: Success status
        """
        return await self.sessions.update_context(session_id, updates)

    async def get_full_context(self, session_id: str) -> Dict[str, Any]:
        """
        Build comprehensive context for session.

        @param session_id: Session ID
        @return: Full context dictionary
        """
        session = await self.sessions.get_session(session_id)
        if not session:
            return {}

        context = {
            "session": session.context.dict(),
            "conversation": [
                {
                    "role": turn.role,
                    "content": turn.content,
                    "timestamp": turn.timestamp.isoformat()
                }
                for turn in session.context.conversation
            ]
        }

        # Add user context if available
        if session.context.user_id:
            user = await self.users.get_user(session.context.user_id)
            if user:
                context["user"] = {
                    "preferences": user.preferences.dict(),
                    "history": user.search_history[-5:],  # Last 5 searches
                    "favorites": user.favorite_events[:5]
                }

        # Find similar past conversations
        if session.context.current_query:
            similar = await self.conversations.find_similar(
                session.context.current_query,
                limit=3,
                user_id=session.context.user_id
            )
            context["similar_conversations"] = [
                {"id": c.id, "summary": c.summary}
                for c in similar
            ]

        return context

    async def end_session(self,
                         session_id: str,
                         save_conversation: bool = True) -> Optional[str]:
        """
        End session and optionally save conversation.

        @param session_id: Session ID
        @param save_conversation: Whether to persist conversation
        @return: Conversation ID if saved
        """
        session = await self.sessions.get_session(session_id)
        if not session:
            return None

        conversation_id = None

        # Save conversation if requested
        if save_conversation and session.context.conversation:
            # Generate summary
            summary = self._generate_summary(session.context)

            # Prepare messages
            messages = [
                {
                    "timestamp": turn.timestamp,
                    "role": turn.role,
                    "content": turn.content,
                    "metadata": turn.metadata
                }
                for turn in session.context.conversation
            ]

            # Save to conversations
            conversation_id = await self.conversations.save_conversation(
                session_id=session_id,
                messages=messages,
                summary=summary,
                metadata={
                    "user_id": session.context.user_id,
                    "organizer_id": session.context.organizer_id,
                    "intent": session.context.intent,
                    "total_cost": session.context.total_cost
                }
            )

            logger.info(
                f"Conversation saved from session: {session_id}",
                extra={
                    "session_id": session_id,
                    "conversation_id": conversation_id
                }
            )

        # Expire session
        await self.sessions.expire_session(session_id)

        return conversation_id

    def _generate_summary(self, context) -> str:
        """Generate conversation summary from context."""
        # Simple summary generation
        # In production, could use LLM for better summaries

        parts = []

        if context.intent:
            parts.append(f"Intent: {context.intent}")

        if context.current_query:
            parts.append(f"Query: {context.current_query}")

        if context.search_results:
            parts.append(f"Found {len(context.search_results)} results")

        if context.current_event_id:
            parts.append(f"Working on event: {context.current_event_id}")

        return ". ".join(parts) if parts else "General conversation"
```

## Validation Checklist

- [ ] Sessions created with 30-minute TTL
- [ ] Session context persists across turns
- [ ] Conversations saved with full history
- [ ] Semantic search finds similar conversations
- [ ] User preferences loaded into session
- [ ] Expired sessions cleaned automatically
- [ ] Context accumulation works correctly
- [ ] All files under 300 lines
- [ ] Comprehensive logging throughout

## Testing Requirements

```python
"""Test session and conversation management."""

import pytest
from datetime import datetime, timedelta

@pytest.mark.asyncio
async def test_session_lifecycle():
    """Test complete session lifecycle."""
    manager = SessionManager(db_manager)
    await manager.initialize()

    # Create session
    session = await manager.create_or_get_session(
        user_id="usr_test"
    )
    assert session.id

    # Add conversation turns
    await manager.add_turn(
        session.id,
        "user",
        "Find jazz events tonight"
    )

    await manager.add_turn(
        session.id,
        "assistant",
        "I found 3 jazz events tonight..."
    )

    # Get full context
    context = await manager.get_full_context(session.id)
    assert len(context["conversation"]) == 2

    # End session with conversation save
    conv_id = await manager.end_session(
        session.id,
        save_conversation=True
    )
    assert conv_id

@pytest.mark.asyncio
async def test_session_expiry():
    """Test automatic session expiry."""
    sessions = SessionsCollection(db_manager)
    await sessions.initialize()

    # Create session with short TTL
    session = await sessions.create_session(
        user_id="usr_test",
        ttl_minutes=1
    )

    # Should be active
    retrieved = await sessions.get_session(session.id)
    assert retrieved is not None

    # Wait for expiry
    await asyncio.sleep(61)

    # Should be expired
    retrieved = await sessions.get_session(session.id)
    assert retrieved is None
```

## Expected Outcomes

1. **Stateful Conversations**: Natural multi-turn interactions
2. **Context Preservation**: Complete context across turns
3. **Auto-Cleanup**: Expired sessions removed automatically
4. **Conversation History**: Searchable chat archives
5. **User Continuity**: Preferences persist across sessions

## Next Steps

After completing Recipe 008:

1. Proceed to Recipe 009 (Performance Collections)
2. Implement collaborative enhancement flow
3. Add conversation analytics
4. Build recommendation engine

---

_"State management is the soul of interactive systems."_
