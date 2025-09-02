"""
Server-Sent Events (SSE) handler for streaming responses.

This module provides:
- SSE message formatting
- Event stream management
- Connection handling
- Error recovery
"""

import json
import logging
from typing import Dict, Any, Optional, AsyncGenerator
from dataclasses import dataclass, asdict
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class SSEEventType(str, Enum):
    """Types of SSE events."""
    CONTENT = "content"          # Response content chunks
    CITATIONS = "citations"       # Citation information
    SUGGESTIONS = "suggestions"   # Follow-up suggestions
    ERROR = "error"              # Error messages
    METADATA = "metadata"        # Processing metadata
    HEARTBEAT = "heartbeat"      # Keep-alive signal
    DONE = "done"                # Stream completion


@dataclass
class SSEMessage:
    """
    SSE message container.
    
    Attributes:
        event: Event type
        data: Event data
        id: Optional event ID
        retry: Optional retry interval in ms
    """
    event: SSEEventType
    data: Any
    id: Optional[str] = None
    retry: Optional[int] = None
    
    def format(self) -> str:
        """
        Format message as SSE string.
        
        Returns:
            SSE-formatted string
        """
        lines = []
        
        # Add event type
        lines.append(f"event: {self.event}")
        
        # Add optional ID
        if self.id:
            lines.append(f"id: {self.id}")
        
        # Add optional retry
        if self.retry:
            lines.append(f"retry: {self.retry}")
        
        # Format data
        if isinstance(self.data, str):
            # String data - send directly
            lines.append(f"data: {self.data}")
        else:
            # Complex data - JSON encode
            json_data = json.dumps(self.data, ensure_ascii=False)
            lines.append(f"data: {json_data}")
        
        # SSE messages end with double newline
        return "\n".join(lines) + "\n\n"


class SSEHandler:
    """
    Handles SSE streaming for real-time responses.
    
    This handler provides:
    - Message formatting and streaming
    - Connection lifecycle management
    - Error handling and recovery
    - Heartbeat for connection keep-alive
    """
    
    def __init__(self):
        """Initialize SSE handler."""
        self.default_retry = 3000  # 3 seconds
        self.heartbeat_interval = 30  # 30 seconds
        
        logger.info("📡 Initialized SSEHandler")
    
    async def stream_response(self,
                             response_generator: AsyncGenerator,
                             session_id: str) -> AsyncGenerator[str, None]:
        """
        Stream response with SSE formatting.
        
        Args:
            response_generator: Async generator producing response events
            session_id: Session identifier for tracking
            
        Yields:
            SSE-formatted strings
        """
        event_id = 0
        start_time = datetime.now()
        
        try:
            # Send initial metadata
            metadata_msg = SSEMessage(
                event=SSEEventType.METADATA,
                data={
                    "session_id": session_id,
                    "started_at": start_time.isoformat(),
                    "version": "1.0"
                },
                id=str(event_id)
            )
            yield metadata_msg.format()
            event_id += 1
            
            # Stream response events
            async for event in response_generator:
                # Parse event type and data
                if isinstance(event, dict):
                    event_type = event.get("type", SSEEventType.CONTENT)
                    event_data = event.get("data", "")
                else:
                    # Assume content chunk
                    event_type = SSEEventType.CONTENT
                    event_data = event
                
                # Create SSE message
                message = SSEMessage(
                    event=SSEEventType(event_type),
                    data=event_data,
                    id=str(event_id),
                    retry=self.default_retry
                )
                
                yield message.format()
                event_id += 1
                
                # Check for completion
                if event_type == SSEEventType.DONE or event_data == "[DONE]":
                    break
            
            # Send completion event
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            
            done_msg = SSEMessage(
                event=SSEEventType.DONE,
                data={
                    "status": "completed",
                    "elapsed_ms": elapsed_ms,
                    "event_count": event_id
                },
                id=str(event_id)
            )
            yield done_msg.format()
            
            logger.info(f"✅ SSE stream completed: {event_id} events in {elapsed_ms}ms")
            
        except Exception as e:
            logger.error(f"❌ SSE streaming error: {e}")
            
            # Send error event
            error_msg = SSEMessage(
                event=SSEEventType.ERROR,
                data={
                    "error": str(e),
                    "message": "Stream interrupted. Please retry."
                },
                id=str(event_id)
            )
            yield error_msg.format()
    
    def format_content_chunk(self, chunk: str, event_id: int = 0) -> str:
        """
        Format a content chunk for SSE.
        
        Args:
            chunk: Content chunk to send
            event_id: Event ID
            
        Returns:
            SSE-formatted string
        """
        message = SSEMessage(
            event=SSEEventType.CONTENT,
            data=chunk,
            id=str(event_id)
        )
        return message.format()
    
    def format_citations(self, citations: list, event_id: int = 0) -> str:
        """
        Format citations for SSE.
        
        Args:
            citations: List of citation objects
            event_id: Event ID
            
        Returns:
            SSE-formatted string
        """
        message = SSEMessage(
            event=SSEEventType.CITATIONS,
            data=citations,
            id=str(event_id)
        )
        return message.format()
    
    def format_suggestions(self, suggestions: list, event_id: int = 0) -> str:
        """
        Format follow-up suggestions for SSE.
        
        Args:
            suggestions: List of suggestion strings
            event_id: Event ID
            
        Returns:
            SSE-formatted string
        """
        message = SSEMessage(
            event=SSEEventType.SUGGESTIONS,
            data=suggestions,
            id=str(event_id)
        )
        return message.format()
    
    def format_error(self, error: str, event_id: int = 0) -> str:
        """
        Format error message for SSE.
        
        Args:
            error: Error message
            event_id: Event ID
            
        Returns:
            SSE-formatted string
        """
        message = SSEMessage(
            event=SSEEventType.ERROR,
            data={"error": error},
            id=str(event_id),
            retry=self.default_retry * 2  # Longer retry on error
        )
        return message.format()
    
    def format_heartbeat(self, event_id: int = 0) -> str:
        """
        Format heartbeat message for SSE.
        
        Args:
            event_id: Event ID
            
        Returns:
            SSE-formatted string
        """
        message = SSEMessage(
            event=SSEEventType.HEARTBEAT,
            data={"timestamp": datetime.now().isoformat()},
            id=str(event_id)
        )
        return message.format()
    
    async def stream_with_heartbeat(self,
                                   response_generator: AsyncGenerator,
                                   session_id: str) -> AsyncGenerator[str, None]:
        """
        Stream response with periodic heartbeats.
        
        Args:
            response_generator: Response generator
            session_id: Session ID
            
        Yields:
            SSE-formatted strings with heartbeats
        """
        import asyncio
        
        last_heartbeat = datetime.now()
        event_id = 0
        
        async for event in self.stream_response(response_generator, session_id):
            yield event
            
            # Check if heartbeat needed
            now = datetime.now()
            if (now - last_heartbeat).seconds > self.heartbeat_interval:
                yield self.format_heartbeat(event_id)
                last_heartbeat = now
                event_id += 1
