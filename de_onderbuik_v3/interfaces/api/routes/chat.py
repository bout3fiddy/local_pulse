"""
Chat Interface API Routes

Handles chat messages, file uploads, and branching conversation logic.

@module: de_onderbuik_v3.interfaces.api.routes.chat
@requires: FastAPI, Pydantic
"""

import asyncio
import base64
import json
import logging
import uuid
from typing import Optional, List, Dict, Any, Callable
from datetime import datetime

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from de_onderbuik_v3.ai.graphs.conversation import ConversationGraph
from de_onderbuik_v3.services.session_manager import SessionManager
from de_onderbuik_v3.services.handlers.poster_handler import get_poster_upload_handler
from de_onderbuik_v3.core.config.settings import settings

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/chat", tags=["Chat Interface"])

# Initialize services
session_manager = SessionManager()
conversation_graph = ConversationGraph()
poster_handler = get_poster_upload_handler()

# Import the shared job manager from jobs module
from ..routes.jobs import job_manager

# Register conversation handler with job manager
async def conversation_handler(input_data: Dict[str, Any], update_progress: Callable[[int], None]) -> Dict[str, Any]:
    """
    Handle conversation processing jobs.
    
    @param input_data: Dictionary containing query, session_id, user_id, and extracted_content
    @param update_progress: Progress update callback
    @returns: Conversation result with response, citations, and suggestions
    """
    try:
        await update_progress(10)
        
        query = input_data.get("query", "")
        session_id = input_data.get("session_id", "")
        user_id = input_data.get("user_id")
        extracted_content = input_data.get("extracted_content")
        
        # If there's extracted content from image, append it to the query
        if extracted_content:
            query = f"{query}\n\n[Extracted from uploaded image:]\n{extracted_content}"
        
        await update_progress(30)
        
        # Get conversation history from session
        session = await session_manager.load_session(session_id)
        conversation_history = session.messages if session else []
        
        await update_progress(50)
        
        # Process through conversation graph
        result = await conversation_graph.process(
            query=query,
            session_id=session_id,
            user_id=user_id,
            conversation_history=conversation_history
        )
        
        await update_progress(90)
        
        # Update session with new conversation
        await session_manager.update_session(
            session_id=session_id,
            query=input_data.get("original_query", query),
            response=result["response"],
            context_used="",  # Context is handled by conversation graph
            metadata={
                "citations": result.get("citations", []),
                "processing_time_ms": result.get("processing_time_ms", 0),
                "tokens_used": result.get("tokens_used", 0),
                "has_attachment": bool(extracted_content),
                "query_type": result.get("query_type", "")
            }
        )
        
        await update_progress(100)
        
        return {
            "response": result["response"],
            "citations": result.get("citations", []),
            "follow_up_suggestions": result.get("follow_up_suggestions", []),
            "processing_time_ms": result.get("processing_time_ms", 0),
            "tokens_used": result.get("tokens_used", 0),
            "query_type": result.get("query_type", ""),
            "search_results_count": len(result.get("search_results", []))
        }
        
    except Exception as e:
        logger.error(f"Conversation handler error: {str(e)}")
        return {
            "response": "I apologize, but I encountered an error processing your request. Please try again.",
            "error": str(e),
            "citations": [],
            "follow_up_suggestions": []
        }

# Register the handler
job_manager.register_handler("conversation", conversation_handler)


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str
    context_id: Optional[str] = None


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    citations: Optional[List[Dict[str, Any]]] = None
    follow_up_suggestions: Optional[List[str]] = None
    context_id: str
    job_id: Optional[str] = None
    processing_time_ms: Optional[int] = None
    tokens_used: Optional[int] = None


@router.post("", response_model=ChatResponse)
async def chat(
    message: str = Form(...),
    context_id: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None)
) -> ChatResponse:
    """
    Process a chat message with optional file attachment using async job processing.
    
    @param message: User message text
    @param context_id: Optional session context ID for conversation continuity
    @param file: Optional file upload (typically an image)
    @returns: Chat response with job ID for streaming or immediate response
    """
    try:
        logger.info(f"Processing chat request - Message length: {len(message)}, Has file: {file is not None}, Context: {context_id}")
        
        # Generate or retrieve context ID
        if not context_id:
            context_id = str(uuid.uuid4())
            logger.info(f"Generated new context ID: {context_id}")
        
        # Get or create session
        session = await session_manager.load_session(context_id)
        
        # Process file if present
        extracted_content = None
        if file:
            logger.info(f"Processing uploaded file: {file.filename}, Type: {file.content_type}")
            
            # Read file content
            file_content = await file.read()
            
            # Process image using poster handler
            try:
                # Convert to base64 for poster handler
                image_base64 = base64.b64encode(file_content).decode('utf-8')
                
                # Process through poster handler
                async def progress_callback(progress: int):
                    pass  # Progress tracking for poster processing
                
                poster_result = await poster_handler.process(
                    data={
                        'content': image_base64,
                        'user_id': None,  # TODO: Add user authentication
                        'filename': file.filename
                    },
                    update_progress=progress_callback
                )
                
                if poster_result.get('error'):
                    logger.error(f"Error processing poster: {poster_result['error']}")
                    extracted_content = None
                else:
                    extracted_content = poster_result.get('context')
                    logger.info(f"Successfully extracted content from poster: {len(extracted_content) if extracted_content else 0} chars")
                    
            except Exception as e:
                logger.error(f"Error processing image: {str(e)}")
                extracted_content = None
        
        # Create job for conversation processing
        job_input = {
            "query": message,
            "original_query": message,  # Keep original for session storage
            "session_id": context_id,
            "user_id": None,  # TODO: Add user authentication
            "extracted_content": extracted_content,
        }
        
        # Create and start conversation job
        job_id = await job_manager.create_job(
            job_type="conversation",
            data=job_input,
            metadata={
                "input_data": job_input,
                "session_id": context_id,
                "has_file": file is not None,
                "filename": file.filename if file else None
            }
        )
        
        logger.info(f"Created conversation job {job_id} for session {context_id}")
        
        # Wait briefly for quick responses (like greetings) or return job ID for streaming
        await asyncio.sleep(0.1)  # Small delay to check if job completes quickly
        
        job = await job_manager.get_job(job_id)
        if job and job.status.value == "complete":
            # Quick response - return immediately
            result = job.result
            logger.info(f"Quick response completed for job {job_id}")
            
            return ChatResponse(
                response=result.get("response", ""),
                citations=result.get("citations", []),
                follow_up_suggestions=result.get("follow_up_suggestions", []),
                context_id=context_id,
                job_id=job_id,
                processing_time_ms=result.get("processing_time_ms", 0),
                tokens_used=result.get("tokens_used", 0)
            )
        else:
            # Long-running job - return job ID for SSE streaming
            logger.info(f"Job {job_id} requires streaming - returning job ID")
            
            return ChatResponse(
                response="Processing your request...",
                citations=[],
                follow_up_suggestions=[],
                context_id=context_id,
                job_id=job_id,
                processing_time_ms=0,
                tokens_used=0
            )
        
    except Exception as e:
        logger.error(f"Error in chat endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))





@router.get("/session/{context_id}")
async def get_session(context_id: str) -> Dict[str, Any]:
    """
    Retrieve session information.
    
    @param context_id: Session context ID
    @returns: Session data
    """
    try:
        session = session_manager.get_session(context_id)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        return {
            "context_id": context_id,
            "messages": session.get("messages", []),
            "created_at": session.get("created_at"),
            "last_activity": session.get("last_activity")
        }
        
    except Exception as e:
        logger.error(f"Error retrieving session: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/session/{context_id}")
async def clear_session(context_id: str) -> Dict[str, str]:
    """
    Clear a conversation session.
    
    @param context_id: Session context ID
    @returns: Confirmation message
    """
    try:
        session_manager.clear_session(context_id)
        logger.info(f"Cleared session: {context_id}")
        
        return {"message": "Session cleared successfully"}
        
    except Exception as e:
        logger.error(f"Error clearing session: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))