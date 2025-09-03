"""
Session management service with atomic operations.

This module provides:
- Session creation and loading
- Atomic session updates
- Conversation history management
- User context integration
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Session summary prompt for creating concise conversation summaries
# Model: thinking task (thinking capability)
# Input tokens: ~300-800 (prompt + conversation history)
# Output tokens: ~50-100 (concise summary under 100 words)
# Cost per query: ~$0.0003-0.001 (lightweight summarization for session management)
# Used in: summarize_session() method for periodic conversation summarization
SESSION_SUMMARY_PROMPT = """Summarize this conversation focusing on:
- User's interests and preferences
- Events/venues discussed  
- Key decisions or choices made

Keep it under 100 words.

Conversation:
{conversation}

Summary:"""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
import json
import asyncio
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import redis.asyncio as redis
from redis.exceptions import WatchError

from google.cloud import firestore
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from de_onderbuik_v3.core.config.settings import get_settings
from de_onderbuik_v3.ai.config.models import get_model_for_task

logger = logging.getLogger(__name__)


@dataclass
class SessionContext:
    """
    Enhanced session with entity memory.
    
    Attributes:
        id: Session identifier
        started_at: Session start time
        messages: Conversation messages
        user_context: User preferences/profile
        context_summary: Summarized conversation context
        metadata: Additional session metadata
        entities: Extracted entities by type (person, venue, event, etc.)
        entity_mentions: Timeline of entity mentions with context
    """
    id: str
    started_at: datetime
    messages: List[Dict[str, Any]]
    user_context: Optional[str] = None
    context_summary: Optional[str] = None
    metadata: Dict[str, Any] = None
    entities: Dict[str, List[str]] = None  # NEW: Entity memory
    entity_mentions: List[Dict[str, Any]] = None  # NEW: Entity timeline
    
    def add_entities(self, new_entities: List[str], entity_type: str = "general"):
        """Add entities to memory with deduplication."""
        if self.entities is None:
            self.entities = {}
        if self.entity_mentions is None:
            self.entity_mentions = []
        
        if entity_type not in self.entities:
            self.entities[entity_type] = []
        
        for entity in new_entities:
            if entity not in self.entities[entity_type]:
                self.entities[entity_type].append(entity)
                self.entity_mentions.append({
                    "entity": entity,
                    "type": entity_type,
                    "timestamp": datetime.now().isoformat(),
                    "query_context": self.messages[-1]["content"] if self.messages else None
                })
    
    def get_recent_entities(self, limit: int = 10) -> List[str]:
        """Get recently mentioned entities for context."""
        if not self.entity_mentions:
            return []
        
        recent = []
        for mention in reversed(self.entity_mentions[-limit:]):
            if mention["entity"] not in recent:
                recent.append(mention["entity"])
        return recent
    
    def to_json(self) -> str:
        """Serialize session to JSON."""
        data = asdict(self)
        # Convert datetime to ISO format
        data['started_at'] = self.started_at.isoformat()
        return json.dumps(data)
    
    @classmethod
    def from_json(cls, json_str: str) -> 'SessionContext':
        """Deserialize session from JSON."""
        data = json.loads(json_str)
        # Convert ISO format back to datetime
        data['started_at'] = datetime.fromisoformat(data['started_at'])
        return cls(**data)


class SessionManager:
    """
    Manages conversation sessions with atomic updates.
    
    This manager provides:
    - Redis-based session storage
    - Atomic operations to prevent race conditions
    - Firestore integration for user data
    - Automatic session summarization
    - Sliding window history management
    """
    
    def __init__(self):
        """Initialize session manager with Redis and Firestore clients."""
        # Get settings
        settings = get_settings()
        
        # Redis for session storage
        self.redis_client = None
        self._redis_initialized = False
        
        # Firestore for user data
        self.firestore_client = firestore.Client()
        
        # LLM for summarization
        self.llm = ChatOpenAI(
            model=get_model_for_task("thinking"),
            temperature=0.3,
            openai_api_key=settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1"
        )
        
        # Configuration
        self.session_ttl = 1800  # 30 minutes
        self.max_messages = 20  # Maximum messages to keep (10 exchanges)
        self.summarize_interval = 10  # Summarize every 10 messages
        
        logger.info("🗂️ Initialized SessionManager")
    
    async def _ensure_redis(self):
        """Ensure Redis client is initialized."""
        if not self._redis_initialized:
            try:
                # Try to connect to Redis
                settings = get_settings()
                self.redis_client = await redis.from_url(
                    settings.REDIS_URL if hasattr(settings, 'REDIS_URL') else "redis://localhost:6379",
                    decode_responses=True
                )
                await self.redis_client.ping()
                self._redis_initialized = True
                logger.info("✅ Connected to Redis")
            except Exception as e:
                logger.warning(f"⚠️ Redis not available, using in-memory fallback: {e}")
                self.redis_client = None
                self._redis_initialized = True
    
    async def load_session(self, 
                          session_id: str, 
                          user_id: Optional[str] = None) -> SessionContext:
        """
        Load or create session context.
        
        Args:
            session_id: Session identifier
            user_id: Optional user identifier
            
        Returns:
            Session context (existing or new)
        """
        await self._ensure_redis()
        
        logger.info(f"📂 Loading session: {session_id}")
        
        # Try to load existing session from Redis
        session_key = f"session:{session_id}"
        session = None
        
        if self.redis_client:
            try:
                session_data = await self.redis_client.get(session_key)
                if session_data:
                    session = SessionContext.from_json(session_data)
                    logger.info(f"✅ Loaded existing session with {len(session.messages)} messages")
            except Exception as e:
                logger.error(f"❌ Failed to load session from Redis: {e}")
        
        # Create new session if not found
        if not session:
            session = SessionContext(
                id=session_id,
                started_at=datetime.now(),
                messages=[],
                metadata={}
            )
            logger.info("🆕 Created new session")
        
        # Load user context if authenticated
        if user_id and not session.user_context:
            try:
                user_doc = self.firestore_client.collection("users").document(user_id).get()
                if user_doc.exists:
                    user_data = user_doc.to_dict()
                    
                    # Build user context from preferences
                    preferences = user_data.get("preferences", {})
                    if preferences:
                        context_parts = []
                        
                        if preferences.get("favorite_genres"):
                            context_parts.append(f"Favorite genres: {', '.join(preferences['favorite_genres'])}")
                        if preferences.get("preferred_venues"):
                            context_parts.append(f"Preferred venues: {', '.join(preferences['preferred_venues'])}")
                        if preferences.get("budget_range"):
                            context_parts.append(f"Budget: {preferences['budget_range']}")
                        if preferences.get("location"):
                            context_parts.append(f"Location: {preferences['location']}")
                        
                        session.user_context = "\n".join(context_parts)
                        logger.info(f"✅ Loaded user preferences for {user_id}")
                    
            except Exception as e:
                logger.error(f"❌ Failed to load user context: {e}")
        
        return session
    
    async def update_session(self,
                           session_id: str,
                           query: str,
                           response: str,
                           context_used: str,
                           metadata: Optional[Dict] = None):
        """
        Update session with new interaction using atomic Redis operations.
        
        Uses WATCH/MULTI/EXEC to ensure atomic updates and prevent race conditions.
        
        Args:
            session_id: Session identifier
            query: User's query
            response: Assistant's response
            context_used: Context that was used
            metadata: Optional metadata for the interaction
        """
        await self._ensure_redis()
        
        logger.info(f"📝 Updating session: {session_id}")
        
        if not self.redis_client:
            # Fallback: no persistence
            logger.warning("⚠️ Redis not available, session update skipped")
            return
        
        session_key = f"session:{session_id}"
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                # Start Redis transaction with optimistic locking
                async with self.redis_client.pipeline() as pipe:
                    # Watch the session key for changes
                    await pipe.watch(session_key)
                    
                    # Get current session data
                    session_data = await pipe.get(session_key)
                    
                    if session_data:
                        session = SessionContext.from_json(session_data)
                    else:
                        session = SessionContext(
                            id=session_id,
                            started_at=datetime.now(),
                            messages=[],
                            metadata={}
                        )
                    
                    # Add new message pair
                    session.messages.append({
                        "role": "user",
                        "content": query,
                        "timestamp": datetime.now().isoformat()
                    })
                    
                    session.messages.append({
                        "role": "assistant", 
                        "content": response,
                        "context_tokens": len(context_used.split()) if context_used else 0,
                        "timestamp": datetime.now().isoformat(),
                        "metadata": metadata
                    })
                    
                    # Extract and store entities from the response
                    if metadata and "entities" in metadata:
                        session.add_entities(metadata["entities"])
                        logger.debug(f"📝 Stored {len(metadata['entities'])} entities in session")
                    
                    # Also check for entities in structured data
                    if metadata and "extracted_filters" in metadata:
                        filters = metadata["extracted_filters"]
                        # Extract location entities
                        if "location" in filters:
                            session.add_entities([filters["location"]], "location")
                        # Extract venue entities
                        if "venue" in filters:
                            session.add_entities([filters["venue"]], "venue")
                        # Extract artist/performer entities
                        if "artist" in filters:
                            session.add_entities([filters["artist"]], "performer")
                    
                    # Maintain sliding window
                    if len(session.messages) > self.max_messages:
                        session.messages = session.messages[-self.max_messages:]
                        logger.debug(f"🔄 Trimmed session to {self.max_messages} messages")
                    
                    # Update session context summary periodically
                    if len(session.messages) % self.summarize_interval == 0:
                        session.context_summary = await self.summarize_session(session.messages)
                        logger.debug("📝 Updated session summary")
                    
                    # Start transaction
                    pipe.multi()
                    
                    # Set with expiration
                    await pipe.setex(
                        session_key,
                        self.session_ttl,
                        session.to_json()
                    )
                    
                    # Execute transaction
                    await pipe.execute()
                    
                    logger.info(f"✅ Session updated successfully (attempt {retry_count + 1})")
                    break
                    
            except WatchError:
                # Key was modified by another client, retry
                retry_count += 1
                if retry_count >= max_retries:
                    logger.error(f"❌ Failed to update session after {max_retries} retries")
                    raise Exception("Session update failed due to concurrent modifications")
                
                # Exponential backoff
                await asyncio.sleep(0.1 * (2 ** retry_count))
                logger.warning(f"⚠️ Session modified by another client, retrying ({retry_count}/{max_retries})")
                
            except Exception as e:
                logger.error(f"❌ Session update failed: {e}")
                raise
    
    async def summarize_session(self, messages: List[Dict]) -> str:
        """
        Create summary of conversation for context.
        
        Args:
            messages: Conversation messages to summarize
            
        Returns:
            Conversation summary
        """
        if not messages:
            return ""
        
        # Format recent conversation
        conversation = []
        for msg in messages[-10:]:  # Last 5 exchanges
            role = msg['role'].capitalize()
            content = msg['content'][:200]  # Truncate long messages
            conversation.append(f"{role}: {content}")
        
        prompt = SESSION_SUMMARY_PROMPT.format(
            conversation=chr(10).join(conversation)
        )
        
        try:
            messages = [
                SystemMessage(content="You are a concise conversation summarizer."),
                HumanMessage(content=prompt)
            ]
            
            response = await self.llm.ainvoke(messages, max_tokens=150)
            return response.content.strip()
            
        except Exception as e:
            logger.error(f"❌ Summarization failed: {e}")
            return ""
    
    async def get_conversation_history(self, 
                                      session_id: str,
                                      limit: Optional[int] = None) -> List[Dict]:
        """
        Get conversation history for a session.
        
        Args:
            session_id: Session identifier
            limit: Optional limit on messages returned
            
        Returns:
            List of conversation messages
        """
        session = await self.load_session(session_id)
        
        messages = session.messages
        if limit:
            messages = messages[-limit:]
        
        return messages
    
    async def clear_session(self, session_id: str):
        """
        Clear a session from storage.
        
        Args:
            session_id: Session identifier
        """
        await self._ensure_redis()
        
        if self.redis_client:
            session_key = f"session:{session_id}"
            try:
                await self.redis_client.delete(session_key)
                logger.info(f"🗑️ Cleared session: {session_id}")
            except Exception as e:
                logger.error(f"❌ Failed to clear session: {e}")
    
    async def extend_session_ttl(self, session_id: str):
        """
        Extend session TTL when user is active.
        
        Args:
            session_id: Session identifier
        """
        await self._ensure_redis()
        
        if self.redis_client:
            session_key = f"session:{session_id}"
            try:
                await self.redis_client.expire(session_key, self.session_ttl)
                logger.debug(f"⏰ Extended TTL for session: {session_id}")
            except Exception as e:
                logger.error(f"❌ Failed to extend session TTL: {e}")
    
    async def get_active_sessions_count(self) -> int:
        """
        Get count of active sessions.
        
        Returns:
            Number of active sessions
        """
        await self._ensure_redis()
        
        if self.redis_client:
            try:
                keys = await self.redis_client.keys("session:*")
                return len(keys)
            except Exception as e:
                logger.error(f"❌ Failed to count active sessions: {e}")
        
        return 0
