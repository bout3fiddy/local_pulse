"""
Conversation API Routes - Conversation Management Endpoints

Purpose:
    REST API endpoints for conversation operations including
    history retrieval, search, and management.

Critical Components:
    - Conversation history endpoints
    - Search functionality
    - Turn processing
    - Memory management

Navigation Guide:
    1. GET /conversations - List user conversations
    2. GET /conversations/{id} - Get specific conversation
    3. POST /conversations/search - Search conversations
    4. POST /conversations/turn - Process conversation turn
    5. DELETE /conversations/{id} - Delete conversation

Design Decisions:
    - Session-based authentication
    - Paginated results
    - Privacy-first approach
    - Comprehensive error handling

Dependencies:
    - Used by: Frontend, CLI tools
    - Depends on: ConversationManager, HistorySearcher, SessionMiddleware
    - External: None

Performance Notes:
    - Turn processing: <200ms
    - History retrieval: <100ms
    - Search: <150ms
    - Memory usage: <5MB per request
"""

from typing import Optional, Dict, List, Any
from datetime import datetime

from fastapi import APIRouter, Request, HTTPException, Depends, Query
from pydantic import BaseModel, Field

from ...core.conversation.conversation_manager import ConversationManager, ConversationResponse
from ...core.conversation.history_search import HistorySearcher, SearchResponse
from ...core.collections.conversations_collection import ConversationsCollection
from ...core.database.chromadb_manager import ChromaDBManager
from ...core.profile.profile_manager import ProfileManager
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

class TurnRequest(BaseModel):
    """Request model for processing a conversation turn."""
    message: str = Field(..., min_length=1, max_length=2000)
    metadata: Optional[Dict[str, Any]] = Field(default_factory=dict)

class SearchRequest(BaseModel):
    """Request model for conversation search."""
    query: str = Field(..., min_length=1, max_length=200)
    search_type: str = Field("hybrid", pattern=r'^(semantic|keyword|hybrid)$')
    limit: int = Field(10, ge=1, le=50)
    filters: Optional[Dict[str, Any]] = Field(default_factory=dict)

class ConversationSummary(BaseModel):
    """Response model for conversation summary."""
    conversation_id: str
    summary: str
    created_at: datetime
    turn_count: int
    last_message: Optional[str]
    entities: List[str] = Field(default_factory=list)

class TurnResponse(BaseModel):
    """Response model for conversation turn."""
    response: str
    turn_id: str
    processing_time_ms: int
    context_tokens: int
    metadata: Dict[str, Any] = Field(default_factory=dict)

class SearchResultResponse(BaseModel):
    """Response model for search result."""
    conversation_id: str
    summary: str
    relevance_score: float
    created_at: datetime
    excerpt: str
    entities: List[str] = Field(default_factory=list)

class SearchApiResponse(BaseModel):
    """Response model for search API."""
    results: List[SearchResultResponse]
    total_found: int
    search_time_ms: int
    suggestions: List[str] = Field(default_factory=list)
    query: str

class ConversationDetail(BaseModel):
    """Response model for detailed conversation."""
    conversation_id: str
    summary: str
    created_at: datetime
    turn_count: int
    messages: List[Dict[str, Any]]
    entities: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

# ============================================================================
# ROUTER FACTORY
# ============================================================================

def create_conversation_router(
    db_manager: ChromaDBManager,
    profile_manager: Optional[ProfileManager] = None
) -> APIRouter:
    """
    Create conversation router with dependencies.
    
    @param db_manager: ChromaDB manager instance
    @param profile_manager: Profile manager instance
    @return: Configured router
    """
    router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])
    
    # Initialize components
    conversation_manager = ConversationManager(db_manager, profile_manager)
    conversations_collection = ConversationsCollection(db_manager)
    history_searcher = HistorySearcher(conversations_collection)

    # ============================================================================
    # CONVERSATION TURN PROCESSING
    # ============================================================================

    @router.post("/turn", response_model=TurnResponse)
    async def process_turn(
        turn_request: TurnRequest,
        session_id: str = Depends(get_current_session_id),
        user_context: UserContext = Depends(get_current_user_context)
    ):
        """
        Process a conversation turn.
        
        @param turn_request: Turn processing request
        @param session_id: Session ID from middleware
        @param user_context: User context from middleware
        @return: Turn response
        @raises HTTPException: If turn processing fails
        """
        try:
            # Determine user ID (could be anonymous)
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            # Process the turn
            response = await conversation_manager.process_turn(
                user_id=user_id,
                session_id=session_id,
                message=turn_request.message,
                metadata=turn_request.metadata
            )
            
            return TurnResponse(
                response=response.response_text,
                turn_id=response.turn_id,
                processing_time_ms=response.processing_time_ms,
                context_tokens=response.updated_context.context_tokens,
                metadata=response.metadata
            )
            
        except Exception as e:
            logger.error(f"Failed to process turn: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to process conversation turn")

    # ============================================================================
    # CONVERSATION HISTORY
    # ============================================================================

    @router.get("/", response_model=List[ConversationSummary])
    async def get_conversations(
        limit: int = Query(10, ge=1, le=50),
        offset: int = Query(0, ge=0),
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Get conversation history for user.
        
        @param limit: Maximum conversations to return
        @param offset: Pagination offset
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: List of conversation summaries
        """
        try:
            # Determine user ID
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            # Get conversation history
            history = await conversation_manager.get_conversation_history(
                user_id=user_id,
                limit=limit,
                offset=offset
            )
            
            # Convert to response format
            summaries = []
            for conv in history:
                summaries.append(ConversationSummary(
                    conversation_id=conv["conversation_id"],
                    summary=conv["summary"],
                    created_at=datetime.fromisoformat(conv["created_at"]),
                    turn_count=conv["turn_count"],
                    last_message=conv.get("last_message"),
                    entities=[]  # Would be populated from conversation data
                ))
            
            return summaries
            
        except Exception as e:
            logger.error(f"Failed to get conversations: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to retrieve conversations")

    @router.get("/{conversation_id}", response_model=ConversationDetail)
    async def get_conversation(
        conversation_id: str,
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Get specific conversation details.
        
        @param conversation_id: Conversation identifier
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Detailed conversation
        @raises HTTPException: If conversation not found or access denied
        """
        try:
            # Get conversation from collection
            conversation = await conversations_collection.get_conversation(conversation_id)
            if not conversation:
                raise HTTPException(status_code=404, detail="Conversation not found")
            
            # Check access permission (user can only see their own conversations)
            user_id = user_context.user_id or f"anonymous_{session_id}"
            if conversation.user_id != user_id:
                raise HTTPException(status_code=403, detail="Access denied")
            
            return ConversationDetail(
                conversation_id=conversation.id,
                summary=conversation.summary,
                created_at=conversation.created_at,
                turn_count=len(conversation.messages),
                messages=conversation.messages,
                entities=[],  # Would extract from conversation
                metadata=conversation.metadata or {}
            )
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to get conversation: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to retrieve conversation")

    # ============================================================================
    # CONVERSATION SEARCH
    # ============================================================================

    @router.post("/search", response_model=SearchApiResponse)
    async def search_conversations(
        search_request: SearchRequest,
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Search through conversation history.
        
        @param search_request: Search request
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Search results
        @raises HTTPException: If search fails
        """
        try:
            # Determine user ID
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            # Perform search
            search_response = await history_searcher.search(
                user_id=user_id,
                query=search_request.query,
                limit=search_request.limit,
                search_type=search_request.search_type,
                filters=search_request.filters
            )
            
            # Convert results to response format
            results = []
            for result in search_response.results:
                results.append(SearchResultResponse(
                    conversation_id=result.conversation_id,
                    summary=result.summary,
                    relevance_score=result.relevance_score,
                    created_at=result.created_at,
                    excerpt=result.excerpt,
                    entities=result.entities
                ))
            
            return SearchApiResponse(
                results=results,
                total_found=search_response.total_found,
                search_time_ms=search_response.search_time_ms,
                suggestions=search_response.suggestions,
                query=search_request.query
            )
            
        except Exception as e:
            logger.error(f"Failed to search conversations: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to search conversations")

    # ============================================================================
    # SPECIALIZED SEARCH ENDPOINTS
    # ============================================================================

    @router.get("/search/by-topic/{topic}")
    async def search_by_topic(
        topic: str,
        limit: int = Query(10, ge=1, le=50),
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Find conversations about a specific topic.
        
        @param topic: Topic to search for
        @param limit: Maximum results
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Matching conversations
        """
        try:
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            results = await history_searcher.search_by_topic(
                user_id=user_id,
                topic=topic,
                limit=limit
            )
            
            return [
                SearchResultResponse(
                    conversation_id=r.conversation_id,
                    summary=r.summary,
                    relevance_score=r.relevance_score,
                    created_at=r.created_at,
                    excerpt=r.excerpt,
                    entities=r.entities
                )
                for r in results
            ]
            
        except Exception as e:
            logger.error(f"Failed to search by topic: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to search by topic")

    @router.get("/search/by-entity/{entity}")
    async def search_by_entity(
        entity: str,
        limit: int = Query(10, ge=1, le=50),
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Find conversations mentioning a specific entity.
        
        @param entity: Entity to search for
        @param limit: Maximum results
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Matching conversations
        """
        try:
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            results = await history_searcher.search_by_entity(
                user_id=user_id,
                entity=entity,
                limit=limit
            )
            
            return [
                SearchResultResponse(
                    conversation_id=r.conversation_id,
                    summary=r.summary,
                    relevance_score=r.relevance_score,
                    created_at=r.created_at,
                    excerpt=r.excerpt,
                    entities=r.entities
                )
                for r in results
            ]
            
        except Exception as e:
            logger.error(f"Failed to search by entity: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to search by entity")

    @router.get("/{conversation_id}/similar")
    async def get_similar_conversations(
        conversation_id: str,
        limit: int = Query(5, ge=1, le=20),
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Find conversations similar to the given one.
        
        @param conversation_id: Reference conversation ID
        @param limit: Maximum results
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Similar conversations
        @raises HTTPException: If conversation not found or access denied
        """
        try:
            # Verify access to the reference conversation
            conversation = await conversations_collection.get_conversation(conversation_id)
            if not conversation:
                raise HTTPException(status_code=404, detail="Conversation not found")
            
            user_id = user_context.user_id or f"anonymous_{session_id}"
            if conversation.user_id != user_id:
                raise HTTPException(status_code=403, detail="Access denied")
            
            # Find similar conversations
            results = await history_searcher.find_similar_conversations(
                conversation_id=conversation_id,
                limit=limit
            )
            
            return [
                SearchResultResponse(
                    conversation_id=r.conversation_id,
                    summary=r.summary,
                    relevance_score=r.relevance_score,
                    created_at=r.created_at,
                    excerpt=r.excerpt,
                    entities=r.entities
                )
                for r in results
            ]
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to find similar conversations: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to find similar conversations")

    # ============================================================================
    # CONVERSATION MANAGEMENT
    # ============================================================================

    @router.delete("/{conversation_id}")
    async def delete_conversation(
        conversation_id: str,
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Delete a conversation.
        
        @param conversation_id: Conversation identifier
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Success message
        @raises HTTPException: If conversation not found or access denied
        """
        try:
            # Get conversation to verify ownership
            conversation = await conversations_collection.get_conversation(conversation_id)
            if not conversation:
                raise HTTPException(status_code=404, detail="Conversation not found")
            
            user_id = user_context.user_id or f"anonymous_{session_id}"
            if conversation.user_id != user_id:
                raise HTTPException(status_code=403, detail="Access denied")
            
            # Delete the conversation
            success = await conversations_collection.delete_conversation(conversation_id)
            if not success:
                raise HTTPException(status_code=500, detail="Failed to delete conversation")
            
            logger.info(
                f"Conversation deleted: {conversation_id}",
                extra={"user_id": user_id, "conversation_id": conversation_id}
            )
            
            return {"message": "Conversation deleted successfully"}
            
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Failed to delete conversation: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to delete conversation")

    @router.post("/{conversation_id}/branch")
    async def branch_conversation(
        conversation_id: str,
        branch_point: int = Query(..., ge=0),
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Create a conversation branch.
        
        @param conversation_id: Source conversation ID
        @param branch_point: Turn number to branch from
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: New session ID for branch
        @raises HTTPException: If branching fails
        """
        try:
            # For now, we'll create a branch using the session ID
            # In production, this would be more sophisticated
            new_session_id = await conversation_manager.branch_conversation(
                session_id=session_id,
                branch_point=branch_point
            )
            
            logger.info(
                f"Conversation branched: {conversation_id} -> {new_session_id}",
                extra={
                    "original_conversation": conversation_id,
                    "new_session": new_session_id,
                    "branch_point": branch_point
                }
            )
            
            return {
                "message": "Conversation branched successfully",
                "new_session_id": new_session_id,
                "branch_point": branch_point
            }
            
        except Exception as e:
            logger.error(f"Failed to branch conversation: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to branch conversation")

    # ============================================================================
    # ANALYTICS AND STATS
    # ============================================================================

    @router.get("/stats/summary")
    async def get_conversation_stats(
        user_context: UserContext = Depends(get_current_user_context),
        session_id: str = Depends(get_current_session_id)
    ):
        """
        Get conversation statistics for user.
        
        @param user_context: User context from middleware
        @param session_id: Session ID from middleware
        @return: Conversation statistics
        """
        try:
            user_id = user_context.user_id or f"anonymous_{session_id}"
            
            # Get basic stats from conversation history
            history = await conversation_manager.get_conversation_history(
                user_id=user_id,
                limit=100  # Get more for stats
            )
            
            total_conversations = len(history)
            total_turns = sum(conv["turn_count"] for conv in history)
            
            # Calculate average turns per conversation
            avg_turns = total_turns / total_conversations if total_conversations > 0 else 0
            
            # Find most recent conversation
            most_recent = None
            if history:
                most_recent = max(
                    history, 
                    key=lambda x: datetime.fromisoformat(x["created_at"])
                )["created_at"]
            
            return {
                "total_conversations": total_conversations,
                "total_turns": total_turns,
                "average_turns_per_conversation": round(avg_turns, 1),
                "most_recent_conversation": most_recent,
                "user_type": "registered" if user_context.user_id else "anonymous"
            }
            
        except Exception as e:
            logger.error(f"Failed to get conversation stats: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to get conversation statistics")

    return router
