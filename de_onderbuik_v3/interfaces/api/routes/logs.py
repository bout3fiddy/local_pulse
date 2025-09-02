"""
Real-time log streaming for web interface.

This module provides SSE endpoints for streaming Python logs directly to the web interface,
allowing developers to see backend errors and debug information in real-time.

@module: logs
@requires: fastapi, asyncio, logging
"""

import asyncio
import logging
import json
from datetime import datetime
from typing import AsyncGenerator, Set
from collections import deque
from threading import Lock

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

# Create router
router = APIRouter()

# Store for log messages and connected clients
class LogStreamManager:
    """
    Manages log streaming to multiple connected clients.
    
    Stores recent logs in a buffer and broadcasts new logs to all connected clients.
    """
    
    def __init__(self, max_logs: int = 1000):
        """
        Initialize log stream manager.
        
        @param max_logs: Maximum number of logs to keep in buffer
        @type max_logs: int
        """
        self.log_buffer: deque = deque(maxlen=max_logs)
        self.clients: Set[asyncio.Queue] = set()
        self.lock = Lock()
        self._setup_handler()
    
    def _setup_handler(self):
        """Set up custom logging handler that captures all logs."""
        handler = StreamingLogHandler(self)
        handler.setLevel(logging.DEBUG)
        
        # Format logs with all details
        formatter = logging.Formatter(
            '[%(asctime)s] [%(levelname)s] %(name)s - %(message)s',
            datefmt='%H:%M:%S'
        )
        handler.setFormatter(formatter)
        
        # Ensure root logger level is DEBUG to capture all logs
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)
        
        # Also ensure key application loggers are set to DEBUG
        app_loggers = [
            'de_onderbuik_v3',
            'api.main',
            'api.routes',
            'de_onderbuik_v3.ai',
            'de_onderbuik_v3.services',
            'de_onderbuik_v3.core',
            'de_onderbuik_v3.interfaces',
            'de_onderbuik_v3.storage',
            'de_onderbuik_v3.workers'
        ]
        
        for logger_name in app_loggers:
            app_logger = logging.getLogger(logger_name)
            app_logger.setLevel(logging.DEBUG)
        
        # Add to root logger to capture all logs
        root_logger.addHandler(handler)
    
    def add_log(self, log_entry: dict):
        """
        Add a log entry and broadcast to all clients.
        
        @param log_entry: Log entry to add
        @type log_entry: dict
        """
        with self.lock:
            self.log_buffer.append(log_entry)
            
            # Broadcast to all connected clients
            disconnected = set()
            for client_queue in self.clients:
                try:
                    client_queue.put_nowait(log_entry)
                except asyncio.QueueFull:
                    # Client is not consuming, mark for removal
                    disconnected.add(client_queue)
            
            # Remove disconnected clients
            self.clients -= disconnected
    
    async def stream_logs(self) -> AsyncGenerator[str, None]:
        """
        Stream logs to a client.
        
        @return: Async generator of log messages
        @rtype: AsyncGenerator[str, None]
        """
        # Create queue for this client
        client_queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        
        # Add to clients set
        with self.lock:
            self.clients.add(client_queue)
            
            # Send recent logs first
            for log_entry in self.log_buffer:
                yield f"data: {json.dumps(log_entry)}\n\n"
        
        try:
            # Stream new logs as they arrive
            while True:
                try:
                    log_entry = await asyncio.wait_for(
                        client_queue.get(),
                        timeout=30.0  # Send keepalive every 30 seconds
                    )
                    yield f"data: {json.dumps(log_entry)}\n\n"
                except asyncio.TimeoutError:
                    # Send keepalive
                    yield f": keepalive\n\n"
        finally:
            # Remove from clients set on disconnect
            with self.lock:
                self.clients.discard(client_queue)


class StreamingLogHandler(logging.Handler):
    """
    Custom log handler that streams logs to the manager.
    """
    
    def __init__(self, manager: LogStreamManager):
        """
        Initialize streaming log handler.
        
        @param manager: Log stream manager instance
        @type manager: LogStreamManager
        """
        super().__init__()
        self.manager = manager
    
    def emit(self, record: logging.LogRecord):
        """
        Emit a log record to the stream.
        
        @param record: Log record to emit
        @type record: logging.LogRecord
        """
        try:
            # Create log entry
            log_entry = {
                "timestamp": datetime.fromtimestamp(record.created).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": self.format(record),
                "pathname": record.pathname,
                "lineno": record.lineno,
                "funcName": record.funcName
            }
            
            # Add to manager
            self.manager.add_log(log_entry)
        except Exception:
            # Ignore errors in logging to prevent infinite loops
            pass


# Create global log manager instance
log_manager = LogStreamManager()


@router.get("/stream")
async def stream_logs(request: Request):
    """
    SSE endpoint for streaming logs to clients.
    
    @param request: FastAPI request
    @type request: Request
    @return: SSE response with log stream
    @rtype: EventSourceResponse
    """
    logger = logging.getLogger(__name__)
    logger.info("📡 New log stream client connected")
    
    async def generate_logs():
        """Generate log events."""
        try:
            async for log_data in log_manager.stream_logs():
                if await request.is_disconnected():
                    break
                yield log_data
        except Exception as e:
            logger.error(f"Error in log stream: {e}")
        finally:
            logger.info("📡 Log stream client disconnected")
    
    return StreamingResponse(
        generate_logs(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # Disable nginx buffering
        }
    )


@router.get("/recent")
async def get_recent_logs(limit: int = 100):
    """
    Get recent logs from buffer.
    
    @param limit: Maximum number of logs to return
    @type limit: int
    @return: Recent log entries
    @rtype: dict
    """
    with log_manager.lock:
        recent_logs = list(log_manager.log_buffer)[-limit:]
    
    return {
        "logs": recent_logs,
        "total": len(recent_logs)
    }


@router.delete("/clear")
async def clear_logs():
    """
    Clear the log buffer.
    
    @return: Clear confirmation
    @rtype: dict
    """
    with log_manager.lock:
        log_manager.log_buffer.clear()
    
    logging.getLogger(__name__).info("🧹 Log buffer cleared")
    
    return {"message": "Log buffer cleared"}
