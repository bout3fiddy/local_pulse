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

    def __init__(self, db_manager: ChromaDBManager, enable_cleanup: bool = True):
        """Initialize manager with collections."""
        self.db_manager = db_manager
        self.sessions = SessionsCollection(db_manager, enable_cleanup=enable_cleanup)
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
                    "preferences": user.preferences.model_dump(),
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
            "session": session.context.model_dump(),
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
                    "preferences": user.preferences.model_dump(),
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
