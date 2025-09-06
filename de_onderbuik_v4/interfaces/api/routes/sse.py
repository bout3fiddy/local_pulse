"""
SSE Routes - Server-Sent Events for Real-time Streaming

Purpose:
    Provides SSE endpoints for streaming chat responses and updates
    with proper error handling and connection management.

Critical Components:
    - ChatStream: Streams conversation responses
    - EventUpdates: Real-time event updates
    - SystemStatus: Health monitoring stream

Navigation Guide:
    1. See stream_chat() for conversation streaming
    2. Check format_sse_message() for SSE formatting
    3. Review handle_disconnect() for cleanup

Design Decisions:
    - SSE over WebSockets for simplicity
    - Automatic reconnection support
    - Graceful degradation on error
    - Trade-off: Unidirectional vs. complexity

Dependencies:
    - Used by: Frontend chat interface
    - Depends on: core.queue, core.conversation
    - External: None (internal streaming only)

Example Usage:
    GET /api/v1/sse/chat/stream?job_id=123&correlation_id=abc
    # Returns SSE stream with content, citations, metadata

Performance Notes:
    - Connection timeout: 30 seconds
    - Poll interval: 0.5 seconds
    - Memory usage: ~1MB per connection
    - Rate limits: None (internal use)
"""

from fastapi import APIRouter, Request, Query, HTTPException
from fastapi.responses import StreamingResponse
from typing import AsyncGenerator, Optional
import json
import asyncio
import logging
from datetime import datetime

logger = logging.getLogger(__name__)

# Mock QueueService for frontend interface
class MockQueueService:
    """Mock queue service for frontend interface."""
    
    async def get_job_status(self, job_id: str):
        """Mock job status retrieval."""
        # For demo purposes, return a completed job
        return {
            "status": "complete",
            "result": {
                "response": f"Mock response for job {job_id}",
                "processing_time_ms": 1000,
                "tokens_used": 100,
                "cost_estimate": 0.001,
                "cache_hit": False
            }
        }

router = APIRouter(prefix="/api/v1/sse", tags=["sse"])

def format_sse_message(data: dict, event: str = None) -> str:
    """
    Format data as SSE message.
    
    @param data: Data to send in SSE format
    @type data: dict
    @param event: Event type name (optional)
    @type event: str
    @return: Formatted SSE message string
    @rtype: str
    """
    message = ""
    if event:
        message += f"event: {event}\n"
    message += f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    return message

@router.get("/chat/stream")
async def stream_chat(
    request: Request,
    job_id: str = Query(..., description="Job ID to stream results for"),
    correlation_id: Optional[str] = Query(None, description="Request correlation ID"),
    session_id: Optional[str] = Query(None, description="Session ID for context")
) -> StreamingResponse:
    """
    Stream chat responses via SSE.

    Event types:
    - connected: Initial connection confirmation
    - content: Main response content (streaming)
    - citation: Source citations
    - suggestions: Follow-up suggestions
    - metadata: Processing information (timing, tokens)
    - progress: Processing progress updates
    - done: Stream complete
    - error: Error occurred

    @param request: FastAPI request object
    @param job_id: Job ID to stream results for
    @param correlation_id: Request correlation ID for tracking
    @param session_id: Session ID for user context
    @return: SSE streaming response
    @raises HTTPException: If job not found or stream error
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for chat streaming."""
        
        start_time = datetime.now()
        logger.info(
            "Starting SSE chat stream",
            extra={
                "job_id": job_id,
                "correlation_id": correlation_id,
                "session_id": session_id,
                "client_ip": request.client.host if request.client else "unknown"
            }
        )

        try:
            # Initialize queue service
            queue_service = MockQueueService()

            # Initial connection confirmation
            yield format_sse_message(
                {
                    "type": "connected",
                    "job_id": job_id,
                    "timestamp": datetime.now().isoformat()
                },
                "connected"
            )

            # Poll for job completion
            max_wait = 30  # seconds
            poll_interval = 0.5
            waited = 0
            last_progress = -1

            while waited < max_wait:
                # Check if client disconnected
                if await request.is_disconnected():
                    logger.info(
                        "Client disconnected during SSE stream",
                        extra={"job_id": job_id, "correlation_id": correlation_id}
                    )
                    break

                # Get job status
                try:
                    job = await queue_service.get_job_status(job_id)
                except Exception as e:
                    logger.error(
                        f"Error getting job status: {e}",
                        extra={"job_id": job_id, "correlation_id": correlation_id}
                    )
                    yield format_sse_message(
                        {"type": "error", "content": "Failed to get job status"},
                        "error"
                    )
                    break

                if not job:
                    logger.warning(
                        f"Job not found: {job_id}",
                        extra={"job_id": job_id, "correlation_id": correlation_id}
                    )
                    yield format_sse_message(
                        {"type": "error", "content": "Job not found"},
                        "error"
                    )
                    break

                # Handle completed job
                if job.get("status") == "complete":
                    logger.info(
                        "Job completed, streaming results",
                        extra={"job_id": job_id, "correlation_id": correlation_id}
                    )

                    result = job.get("result", {})

                    # Send main content
                    if response_content := result.get("response"):
                        yield format_sse_message(
                            {
                                "type": "content",
                                "data": response_content
                            },
                            "content"
                        )

                    # Send citations
                    for citation in result.get("citations", []):
                        yield format_sse_message(citation, "citation")

                    # Send follow-up suggestions
                    if suggestions := result.get("follow_up_suggestions"):
                        yield format_sse_message(
                            {"suggestions": suggestions},
                            "suggestions"
                        )

                    # Send metadata
                    metadata = {
                        "processing_time_ms": result.get("processing_time_ms", 0),
                        "tokens_used": result.get("tokens_used", 0),
                        "cost_estimate": result.get("cost_estimate", 0.0),
                        "cache_hit": result.get("cache_hit", False)
                    }
                    yield format_sse_message(metadata, "metadata")

                    # Signal completion
                    yield format_sse_message(
                        {
                            "type": "done",
                            "job_id": job_id,
                            "timestamp": datetime.now().isoformat()
                        },
                        "done"
                    )
                    break

                # Handle failed job
                elif job.get("status") == "error":
                    error_message = job.get("error", "Processing failed")
                    logger.error(
                        f"Job failed: {error_message}",
                        extra={"job_id": job_id, "correlation_id": correlation_id}
                    )
                    
                    yield format_sse_message(
                        {"type": "error", "content": error_message},
                        "error"
                    )
                    break

                # Send progress updates
                elif job.get("progress", 0) > last_progress:
                    progress = job.get("progress", 0)
                    last_progress = progress
                    
                    yield format_sse_message(
                        {
                            "progress": progress,
                            "status": job.get("status", "processing")
                        },
                        "progress"
                    )

                await asyncio.sleep(poll_interval)
                waited += poll_interval

            # Handle timeout
            if waited >= max_wait:
                logger.warning(
                    f"SSE stream timeout for job {job_id}",
                    extra={"job_id": job_id, "correlation_id": correlation_id}
                )
                yield format_sse_message(
                    {"type": "error", "content": "Request timeout"},
                    "error"
                )

        except asyncio.CancelledError:
            logger.info(
                f"SSE stream cancelled for job {job_id}",
                extra={"job_id": job_id, "correlation_id": correlation_id}
            )
            raise

        except Exception as e:
            logger.exception(
                f"SSE stream error: {e}",
                extra={"job_id": job_id, "correlation_id": correlation_id}
            )
            yield format_sse_message(
                {"type": "error", "content": "Stream error"},
                "error"
            )

        finally:
            duration = (datetime.now() - start_time).total_seconds()
            logger.info(
                "SSE stream completed",
                extra={
                    "job_id": job_id,
                    "correlation_id": correlation_id,
                    "duration_seconds": duration
                }
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control"
        }
    )

@router.get("/events/updates")
async def stream_event_updates(
    request: Request,
    event_ids: Optional[str] = Query(None, description="Comma-separated event IDs to watch"),
    correlation_id: Optional[str] = Query(None, description="Request correlation ID")
) -> StreamingResponse:
    """
    Stream real-time event updates.

    Event types:
    - event_updated: Event data changed
    - event_deleted: Event removed
    - new_event: New event added
    - heartbeat: Connection keepalive

    @param request: FastAPI request object
    @param event_ids: Comma-separated event IDs to watch
    @param correlation_id: Request correlation ID
    @return: SSE streaming response for event updates
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for event updates."""
        
        logger.info(
            "Starting SSE event updates stream",
            extra={
                "event_ids": event_ids,
                "correlation_id": correlation_id
            }
        )

        try:
            # Initial connection
            yield format_sse_message(
                {"type": "connected", "watching": event_ids},
                "connected"
            )

            # Keep connection alive with periodic heartbeats
            heartbeat_interval = 30  # seconds
            last_heartbeat = datetime.now()

            while True:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                # Send heartbeat
                now = datetime.now()
                if (now - last_heartbeat).total_seconds() >= heartbeat_interval:
                    yield format_sse_message(
                        {"type": "heartbeat", "timestamp": now.isoformat()},
                        "heartbeat"
                    )
                    last_heartbeat = now

                # TODO: Implement actual event watching logic
                # This would integrate with the event collection to monitor changes
                
                await asyncio.sleep(5)  # Check every 5 seconds

        except asyncio.CancelledError:
            logger.info(
                "SSE event updates stream cancelled",
                extra={"correlation_id": correlation_id}
            )
            raise

        except Exception as e:
            logger.exception(
                f"SSE event updates error: {e}",
                extra={"correlation_id": correlation_id}
            )
            yield format_sse_message(
                {"type": "error", "content": "Stream error"},
                "error"
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@router.get("/system/status")
async def stream_system_status(
    request: Request,
    correlation_id: Optional[str] = Query(None, description="Request correlation ID")
) -> StreamingResponse:
    """
    Stream system health and status updates.

    Event types:
    - system_status: Overall system health
    - queue_stats: Queue processing statistics
    - performance_metrics: System performance data
    - error_rates: Error rate monitoring

    @param request: FastAPI request object
    @param correlation_id: Request correlation ID
    @return: SSE streaming response for system status
    """

    async def status_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events for system status."""
        
        logger.info(
            "Starting SSE system status stream",
            extra={"correlation_id": correlation_id}
        )

        try:
            # Initial connection
            yield format_sse_message(
                {"type": "connected"},
                "connected"
            )

            while True:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                # Get system status (placeholder)
                status = {
                    "timestamp": datetime.now().isoformat(),
                    "status": "healthy",
                    "uptime_seconds": 3600,  # TODO: Get actual uptime
                    "active_connections": 1,  # TODO: Get actual count
                    "memory_usage_mb": 128,  # TODO: Get actual memory
                    "queue_depth": 0  # TODO: Get actual queue depth
                }

                yield format_sse_message(status, "system_status")

                await asyncio.sleep(10)  # Update every 10 seconds

        except asyncio.CancelledError:
            logger.info(
                "SSE system status stream cancelled",
                extra={"correlation_id": correlation_id}
            )
            raise

        except Exception as e:
            logger.exception(
                f"SSE system status error: {e}",
                extra={"correlation_id": correlation_id}
            )
            yield format_sse_message(
                {"type": "error", "content": "Stream error"},
                "error"
            )

    return StreamingResponse(
        status_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
