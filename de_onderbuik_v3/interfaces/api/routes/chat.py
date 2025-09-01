"""
Chat Interface API Routes

Handles chat messages, file uploads, and branching conversation logic.

@module: de_onderbuik_v3.interfaces.api.routes.chat
@requires: FastAPI, Pydantic
"""

import json
import logging
import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime

from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from de_onderbuik_v3.ai.graphs.chat_graph import ChatGraph
from de_onderbuik_v3.services.session_manager import SessionManager
from de_onderbuik_v3.services.processors.image_processor import ImageProcessor
from de_onderbuik_v3.core.config.settings import settings

# Configure logging
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/chat", tags=["Chat Interface"])

# Initialize services
session_manager = SessionManager()
chat_graph = ChatGraph()
image_processor = ImageProcessor()


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str
    context_id: Optional[str] = None


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    branches: Optional[List[str]] = None
    context_id: str


@router.post("", response_model=ChatResponse)
async def chat(
    message: str = Form(...),
    context_id: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None)
) -> ChatResponse:
    """
    Process a chat message with optional file attachment.
    
    @param message: User message text
    @param context_id: Optional session context ID for conversation continuity
    @param file: Optional file upload (typically an image)
    @returns: Chat response with bot reply, branch suggestions, and context ID
    """
    try:
        logger.info(f"Processing chat request - Message length: {len(message)}, Has file: {file is not None}, Context: {context_id}")
        
        # Generate or retrieve context ID
        if not context_id:
            context_id = str(uuid.uuid4())
            logger.info(f"Generated new context ID: {context_id}")
        
        # Get or create session
        session = session_manager.get_or_create_session(context_id)
        
        # Process file if present
        extracted_content = None
        if file:
            logger.info(f"Processing uploaded file: {file.filename}, Type: {file.content_type}")
            
            # Read file content
            file_content = await file.read()
            
            # Process image to extract event information
            try:
                extracted_content = await image_processor.process_image(
                    file_content,
                    filename=file.filename
                )
                logger.info(f"Successfully extracted content from image: {len(extracted_content) if extracted_content else 0} chars")
            except Exception as e:
                logger.error(f"Error processing image: {str(e)}")
                extracted_content = None
        
        # Combine message with extracted content
        full_message = message
        if extracted_content:
            full_message = f"{message}\n\n[Extracted from uploaded image:]\n{extracted_content}"
        
        # Process through chat graph
        try:
            response = await chat_graph.process_message(
                message=full_message,
                session=session,
                context={
                    "has_file": file is not None,
                    "original_message": message,
                    "extracted_content": extracted_content
                }
            )
            
            # Update session
            session_manager.update_session(context_id, {
                "last_message": message,
                "last_response": response.get("response", ""),
                "last_activity": datetime.utcnow().isoformat()
            })
            
        except Exception as e:
                logger.error(f"Error processing message through chat graph: {str(e)}")
                response = {
                    "response": "I encountered an error processing your message. Please try again.",
                    "branches": []
                }
        
        # Generate branch suggestions based on context
        branches = generate_branch_suggestions(
            message=message,
            response=response.get("response", ""),
            session=session
        )
        
        logger.info(f"Chat response generated - Response length: {len(response.get('response', ''))}, Branches: {len(branches)}")
        
        return ChatResponse(
            response=response.get("response", "I'm processing your request..."),
            branches=branches if branches else None,
            context_id=context_id
        )
        
    except Exception as e:
        logger.error(f"Error in chat endpoint: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


def generate_branch_suggestions(
    message: str,
    response: str,
    session: Dict[str, Any]
) -> List[str]:
    """
    Generate intelligent branch suggestions based on conversation context.
    
    @param message: User's message
    @param response: Bot's response
    @param session: Current session data
    @returns: List of branch suggestions
    """
    branches = []
    
    try:
        # Analyze message content for context
        message_lower = message.lower()
        response_lower = response.lower()
        
        # Event-related branches
        if any(word in message_lower for word in ["event", "tonight", "today", "weekend"]):
            if "jazz" in response_lower:
                branches.append("Show rock events instead")
            if "tonight" in message_lower:
                branches.append("Check tomorrow's events")
            if "venue" not in message_lower:
                branches.append("Tell me about the venues")
        
        # Venue-related branches  
        if "venue" in message_lower or "place" in message_lower:
            branches.append("Show events at this venue")
            branches.append("Find similar venues")
        
        # Time-based branches
        if any(day in message_lower for day in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]):
            branches.append("Show the whole week")
        
        # Poster analysis branches
        if session.get("has_file") or "poster" in message_lower:
            branches.append("Find similar events")
            branches.append("Tell me more about the artist")
            branches.append("Add to my calendar")
        
        # General exploration branches
        if len(branches) == 0:
            if "events" not in message_lower:
                branches.append("Show me upcoming events")
            branches.append("Explore a different genre")
        
        # Limit to 3 most relevant branches
        branches = branches[:3]
        
    except Exception as e:
        logger.error(f"Error generating branch suggestions: {str(e)}")
    
    return branches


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