"""Server-Sent Events endpoints for real-time streaming.

@module: sse
@requires: fastapi, asyncio
"""

from fastapi import APIRouter, Request, Query, HTTPException
from fastapi.responses import StreamingResponse, Response
from typing import AsyncGenerator, Optional, Dict, Any
import asyncio
import json
import logging
from datetime import datetime

from ...web.security import sanitize_user_input
# Simple SSE message formatter to replace UIHelpers
def format_sse_message(data: Any, event: str = None) -> str:
    """Format data as SSE message."""
    message = ""
    if event:
        message += f"event: {event}\n"
    if isinstance(data, str):
        message += f"data: {data}\n\n"
    else:
        message += f"data: {json.dumps(data)}\n\n"
    return message
from ....core.jobs import JobStatus
from ....ai.graphs.conversation import ConversationGraph
from ....services.session_manager import SessionManager

logger = logging.getLogger(__name__)

# Router setup
router = APIRouter(tags=["sse"])

# Import shared job manager from jobs module
from ..routes.jobs import job_manager

# Service instances
session_manager = SessionManager()


@router.get("/chat/stream")
async def chat_stream(
    request: Request,
    job_id: str = Query(...),
    session_id: Optional[str] = Query(None)
):
    """Stream chat responses via SSE.
    
    @param request: FastAPI request
    @type request: Request
    @param job_id: Job identifier for chat processing
    @type job_id: str
    @param session_id: Session identifier
    @type session_id: Optional[str]
    @return: SSE stream
    @rtype: StreamingResponse
    """
    logger.info(
        "Starting chat stream for job %s, session %s",
        job_id,
        session_id
    )
    
    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for chat stream.
        
        @yields: SSE formatted messages
        @ytype: str
        """
        try:
            # Send initial status
            yield format_sse_message(
                data={
                    "type": "status",
                    "content": "Thinking...",
                    "typing_speed": 50
                },
                event="status"
            )
            
            # Get job and process
            job = await job_manager.get_job(job_id)
            if not job:
                yield format_sse_message(
                    data={"type": "error", "content": "Job not found"},
                    event="error"
                )
                return
            
            # Wait for job to complete or stream partial results
            max_wait = 30  # 30 seconds timeout
            waited = 0
            
            while waited < max_wait:
                job = await job_manager.get_job(job_id)
                
                if job.status == JobStatus.COMPLETE:
                    # Stream the response with typing effect
                    result = job.result
                    response = result.get("response", "")
                    citations = result.get("citations", [])
                    follow_up_suggestions = result.get("follow_up_suggestions", [])
                    
                    # Send main content
                    yield format_sse_message(
                        data={
                            "type": "content",
                            "data": sanitize_user_input(response),
                            "typing_speed": 30
                        },
                        event="content"
                    )
                    
                    # Send citations if any
                    if citations:
                        for i, citation in enumerate(citations):
                            yield format_sse_message(
                                data={
                                    "type": "citation",
                                    "number": citation.get("number", str(i + 1)),
                                    "preview": sanitize_user_input(citation.get("preview", "")),
                                    "metadata": citation.get("metadata", {}),
                                    "score": citation.get("score", 0)
                                },
                                event="citation"
                            )
                    
                    # Send follow-up suggestions if any
                    if follow_up_suggestions:
                        yield format_sse_message(
                            data={
                                "type": "suggestions",
                                "suggestions": [sanitize_user_input(s) for s in follow_up_suggestions]
                            },
                            event="suggestions"
                        )
                    
                    # Send processing metadata
                    yield format_sse_message(
                        data={
                            "type": "metadata",
                            "processing_time_ms": result.get("processing_time_ms", 0),
                            "tokens_used": result.get("tokens_used", 0),
                            "query_type": result.get("query_type", ""),
                            "search_results_count": result.get("search_results_count", 0)
                        },
                        event="metadata"
                    )
                    
                    # Send completion signal
                    yield format_sse_message(
                        data={"type": "done"},
                        event="done"
                    )
                    break
                
                elif job.status == JobStatus.ERROR:
                    yield format_sse_message(
                        data={
                            "type": "error",
                            "content": sanitize_user_input(job.error or "Processing failed")
                        },
                        event="error"
                    )
                    break
                
                elif job.status == JobStatus.PROCESSING:
                    # Send progress update
                    if job.progress > 0:
                        yield format_sse_message(
                            data={
                                "type": "progress",
                                "progress": job.progress
                            },
                            event="progress"
                        )
                
                # Wait before checking again
                await asyncio.sleep(0.5)
                waited += 0.5
            
            if waited >= max_wait:
                yield format_sse_message(
                    data={"type": "error", "content": "Request timeout"},
                    event="error"
                )
        
        except asyncio.CancelledError:
            logger.info("Chat stream cancelled for job %s", job_id)
            raise
        
        except Exception as e:
            logger.error("Error in chat stream: %s", str(e))
            yield format_sse_message(
                data={"type": "error", "content": "Stream error"},
                event="error"
            )
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        }
    )


@router.get("/events/updates")
async def events_stream(request: Request):
    """Stream event updates via SSE.
    
    @param request: FastAPI request
    @type request: Request
    @return: SSE stream of event updates
    @rtype: StreamingResponse
    """
    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for event updates.
        
        @yields: SSE formatted event updates
        @ytype: str
        """
        try:
            # Send initial connection message
            yield format_sse_message(
                data={"message": "Connected to event stream"},
                event="connected"
            )
            
            # Simulate event updates (in production, this would monitor actual events)
            update_count = 0
            while True:
                await asyncio.sleep(10)  # Check for updates every 10 seconds
                
                # Mock event update
                update_count += 1
                event_update = {
                    "id": f"evt_{update_count:03d}",
                    "type": "new_event",
                    "data": {
                        "name": f"New Event {update_count}",
                        "date": datetime.now().isoformat(),
                        "venue": "Dynamic Venue"
                    }
                }
                
                yield format_sse_message(
                    data=event_update,
                    event="event_update",
                    id=str(update_count)
                )
                
                # Send heartbeat every 5 updates
                if update_count % 5 == 0:
                    yield format_sse_message(
                        data={"ping": "pong"},
                        event="heartbeat"
                    )
        
        except asyncio.CancelledError:
            logger.info("Event stream cancelled")
            raise
        
        except Exception as e:
            logger.error("Error in event stream: %s", str(e))
            yield format_sse_message(
                data={"error": "Stream error"},
                event="error"
            )
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        }
    )


@router.get("/system/status")
async def system_status_stream(request: Request):
    """Stream system status updates via SSE.
    
    @param request: FastAPI request
    @type request: Request
    @return: SSE stream of system status
    @rtype: StreamingResponse
    """
    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for system status.
        
        @yields: SSE formatted status updates
        @ytype: str
        """
        try:
            while True:
                # Get system stats
                job_stats = job_manager.get_stats()
                
                status_data = {
                    "timestamp": datetime.now().isoformat(),
                    "jobs": {
                        "active": job_stats["active_workers"],
                        "handlers": len(job_stats["registered_handlers"])
                    },
                    "cache": {
                        "hits": 1234,  # Mock data
                        "misses": 56
                    },
                    "status": "OPERATIONAL"
                }
                
                yield format_sse_message(
                    data=status_data,
                    event="status_update"
                )
                
                # Update every 5 seconds
                await asyncio.sleep(5)
        
        except asyncio.CancelledError:
            logger.info("Status stream cancelled")
            raise
        
        except Exception as e:
            logger.error("Error in status stream: %s", str(e))
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        }
    )


@router.get("/notifications")
async def notifications_stream(
    request: Request,
    user_id: Optional[str] = Query(None)
):
    """Stream user notifications via SSE.
    
    @param request: FastAPI request
    @type request: Request
    @param user_id: User identifier
    @type user_id: Optional[str]
    @return: SSE stream of notifications
    @rtype: StreamingResponse
    """
    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for notifications.
        
        @yields: SSE formatted notifications
        @ytype: str
        """
        try:
            # Send initial connection
            yield format_sse_message(
                data={"status": "connected"},
                event="connected"
            )
            
            # Simulate notifications
            notification_types = ["info", "success", "warning", "error"]
            notification_count = 0
            
            while True:
                await asyncio.sleep(15)  # Send notification every 15 seconds
                
                notification_count += 1
                notification = {
                    "id": f"notif_{notification_count}",
                    "type": notification_types[notification_count % 4],
                    "title": f"Notification {notification_count}",
                    "message": f"This is notification number {notification_count}",
                    "timestamp": datetime.now().isoformat()
                }
                
                yield format_sse_message(
                    data=notification,
                    event="notification",
                    id=str(notification_count)
                )
        
        except asyncio.CancelledError:
            logger.info("Notification stream cancelled")
            raise
        
        except Exception as e:
            logger.error("Error in notification stream: %s", str(e))
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        }
    )
