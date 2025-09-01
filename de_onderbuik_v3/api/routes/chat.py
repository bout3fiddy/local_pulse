"""
Chat API routes for conversation system.

This module provides:
- Chat endpoints for conversations
- Streaming response support
- Session management
- Citation handling
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime
import uuid

from fastapi import APIRouter, HTTPException, Query, Header, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from de_onderbuik_v3.streaming.response_streamer import ResponseStreamer
from de_onderbuik_v3.streaming.sse_handler import SSEHandler
from de_onderbuik_v3.ai.graphs.conversation import ConversationGraph
from de_onderbuik_v3.services.session_manager import SessionManager

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    query: str = Field(..., description="User's query or message")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    user_id: Optional[str] = Field(None, description="User ID for personalization")
    stream: bool = Field(True, description="Whether to stream the response")
    include_citations: bool = Field(True, description="Include citations in response")
    include_suggestions: bool = Field(True, description="Include follow-up suggestions")


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    response: str = Field(..., description="Generated response")
    session_id: str = Field(..., description="Session ID for future requests")
    citations: list = Field(default_factory=list, description="Citations from response")
    suggestions: list = Field(default_factory=list, description="Follow-up suggestions")
    processing_time_ms: int = Field(..., description="Processing time in milliseconds")
    tokens_used: int = Field(0, description="Tokens used in processing")


class SessionInfo(BaseModel):
    """Session information model."""
    session_id: str
    started_at: str
    message_count: int
    has_user_context: bool


# Initialize services
response_streamer = ResponseStreamer()
sse_handler = SSEHandler()
conversation_graph = ConversationGraph()
session_manager = SessionManager()


@router.post("/", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Process a chat message and generate response.
    
    This endpoint supports both streaming and non-streaming responses.
    For streaming, it returns Server-Sent Events (SSE).
    
    Args:
        request: Chat request with query and options
        
    Returns:
        ChatResponse for non-streaming, SSE stream for streaming
        
    Raises:
        HTTPException: On processing errors
    """
    start_time = datetime.now()
    
    # Generate session ID if not provided
    session_id = request.session_id or str(uuid.uuid4())
    
    logger.info(f"📨 Chat request: session={session_id}, stream={request.stream}")
    
    try:
        if request.stream:
            # Return streaming response
            async def generate():
                async for event in response_streamer.stream_conversation(
                    query=request.query,
                    session_id=session_id,
                    user_id=request.user_id
                ):
                    # Format as SSE
                    formatted = sse_handler.format_content_chunk(
                        json.dumps(event) if isinstance(event, dict) else event
                    )
                    yield formatted
            
            return StreamingResponse(
                generate(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Session-ID": session_id
                }
            )
        
        else:
            # Non-streaming response
            # Load session
            session = await session_manager.load_session(session_id, request.user_id)
            
            # Process through conversation graph
            result = await conversation_graph.process(
                query=request.query,
                session_id=session_id,
                user_id=request.user_id,
                conversation_history=session.messages
            )
            
            # Update session
            if result.get("response") and not result.get("error"):
                await session_manager.update_session(
                    session_id=session_id,
                    query=request.query,
                    response=result["response"],
                    context_used=result.get("assembled_context", ""),
                    metadata={
                        "citations": len(result.get("citations", [])),
                        "tokens_used": result.get("tokens_used", 0)
                    }
                )
            
            # Handle errors
            if result.get("error"):
                logger.error(f"❌ Chat processing error: {result['error']}")
                raise HTTPException(status_code=500, detail=str(result["error"]))
            
            # Prepare response
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            
            return ChatResponse(
                response=result.get("response", ""),
                session_id=session_id,
                citations=result.get("citations", []) if request.include_citations else [],
                suggestions=result.get("follow_up_suggestions", []) if request.include_suggestions else [],
                processing_time_ms=elapsed_ms,
                tokens_used=result.get("tokens_used", 0)
            )
            
    except Exception as e:
        logger.error(f"❌ Chat endpoint error: {e}")
        raise HTTPException(status_code=500, detail=f"Chat processing failed: {str(e)}")


@router.get("/session/{session_id}", response_model=SessionInfo)
async def get_session_info(session_id: str):
    """
    Get information about a chat session.
    
    Args:
        session_id: Session identifier
        
    Returns:
        Session information
        
    Raises:
        HTTPException: If session not found
    """
    try:
        session = await session_manager.load_session(session_id)
        
        return SessionInfo(
            session_id=session.id,
            started_at=session.started_at.isoformat(),
            message_count=len(session.messages),
            has_user_context=bool(session.user_context)
        )
        
    except Exception as e:
        logger.error(f"❌ Failed to get session info: {e}")
        raise HTTPException(status_code=404, detail="Session not found")


@router.delete("/session/{session_id}")
async def clear_session(session_id: str):
    """
    Clear a chat session.
    
    Args:
        session_id: Session identifier
        
    Returns:
        Success message
    """
    try:
        await session_manager.clear_session(session_id)
        return {"message": f"Session {session_id} cleared successfully"}
        
    except Exception as e:
        logger.error(f"❌ Failed to clear session: {e}")
        raise HTTPException(status_code=500, detail="Failed to clear session")


@router.get("/history/{session_id}")
async def get_conversation_history(
    session_id: str,
    limit: Optional[int] = Query(None, description="Limit number of messages")
):
    """
    Get conversation history for a session.
    
    Args:
        session_id: Session identifier
        limit: Optional limit on messages
        
    Returns:
        Conversation history
    """
    try:
        history = await session_manager.get_conversation_history(session_id, limit)
        return {"session_id": session_id, "messages": history}
        
    except Exception as e:
        logger.error(f"❌ Failed to get history: {e}")
        raise HTTPException(status_code=500, detail="Failed to get conversation history")


@router.post("/feedback")
async def submit_feedback(
    session_id: str = Query(..., description="Session ID"),
    message_index: int = Query(..., description="Message index in conversation"),
    feedback: str = Query(..., description="Feedback type: helpful/not_helpful"),
    details: Optional[str] = Query(None, description="Additional feedback details")
):
    """
    Submit feedback for a response.
    
    Args:
        session_id: Session identifier
        message_index: Index of message in conversation
        feedback: Feedback type
        details: Optional feedback details
        
    Returns:
        Success message
    """
    logger.info(f"📝 Feedback received: session={session_id}, message={message_index}, feedback={feedback}")
    
    # TODO: Store feedback in database for analysis
    
    return {
        "message": "Feedback received successfully",
        "session_id": session_id,
        "feedback": feedback
    }


@router.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Returns:
        Service health status
    """
    try:
        # Check if services are initialized
        services_ok = all([
            response_streamer is not None,
            conversation_graph is not None,
            session_manager is not None
        ])
        
        # Check active sessions
        active_sessions = await session_manager.get_active_sessions_count()
        
        return {
            "status": "healthy" if services_ok else "degraded",
            "timestamp": datetime.now().isoformat(),
            "active_sessions": active_sessions,
            "services": {
                "streamer": response_streamer is not None,
                "graph": conversation_graph is not None,
                "session_manager": session_manager is not None
            }
        }
        
    except Exception as e:
        logger.error(f"❌ Health check failed: {e}")
        return {
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }


# Add missing import at the top
import json
