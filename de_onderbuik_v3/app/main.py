#!/usr/bin/env python3
"""
Main FastAPI application for De Onderbuik v3 Web Interface.

This module creates the main FastAPI application instance and includes
all the necessary routes for the web interface, HTMX endpoints, SSE streaming,
and job management.

@module: main
@requires: fastapi, uvicorn
"""

# Load environment variables first, before any other imports
from dotenv import load_dotenv
load_dotenv()

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

# Import route modules from de_onderbuik_v3 (updated paths)
from ..interfaces.web.routes import ui
from ..interfaces.api.routes import sse, jobs, logs, terminal, chat
from ..interfaces.api.dependencies.graph_factory import startup_event, shutdown_event
from ..core.config.settings import get_settings

# Configure logging with rich formatting
import sys
logging.basicConfig(
    level=logging.DEBUG,  # Set to DEBUG for detailed logs
    format='[%(asctime)s] [%(levelname)s] %(name)s - %(message)s',
    datefmt='%H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

# Set specific loggers to appropriate levels
logging.getLogger("uvicorn").setLevel(logging.INFO)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

# Our application logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager.
    
    Handles startup and shutdown events for the FastAPI application.
    
    @param app: FastAPI application instance
    @type app: FastAPI
    @return: Async generator for lifespan management
    @rtype: AsyncGenerator[None, None]
    """
    # Startup
    logger.info("🚀 Starting De Onderbuik v3 Web Interface")
    try:
        await startup_event()
        logger.info("✅ Application startup completed successfully")
    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("🛑 Shutting down De Onderbuik v3 Web Interface")
    try:
        await shutdown_event()
        logger.info("✅ Application shutdown completed successfully")
    except Exception as e:
        logger.error(f"❌ Shutdown failed: {e}")


# Create FastAPI application
app = FastAPI(
    title="De Onderbuik v3 - Event Discovery Terminal",
    description="Hybrid Context-First Architecture for Event Discovery with TUI Web Interface",
    version="3.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check endpoint
@app.get("/health")
async def health_check():
    """
    Health check endpoint for load balancers and monitoring.
    
    @return: Health status information
    @rtype: dict
    """
    try:
        logger.debug("🔍 Health check requested - DEBUG level logging test")
        settings = get_settings()
        logger.debug(f"🔍 Settings loaded: environment={getattr(settings, 'ENVIRONMENT', 'development')}")
        return {
            "status": "healthy",
            "service": "de-onderbuik-v3",
            "version": "3.0.0",
            "environment": getattr(settings, 'ENVIRONMENT', 'development')
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "error": str(e)
            }
        )


# Shutdown endpoint for browser tab close detection
@app.post("/shutdown")
async def shutdown_server():
    """
    Shutdown the server when browser tab is closed.
    
    @return: Shutdown confirmation
    @rtype: dict
    """
    import os
    import signal
    
    logger.info("🛑 Browser tab closed, shutting down server")
    
    # Schedule shutdown after response is sent
    def shutdown():
        os.kill(os.getpid(), signal.SIGTERM)
    
    import threading
    threading.Timer(0.5, shutdown).start()
    
    return {"message": "Server shutting down"}


# Include routers (updated router references)
app.include_router(ui.router, tags=["Web Interface"])
# Font serving now handled by static files
app.include_router(sse.router, prefix="/sse", tags=["SSE"])  # For streaming responses
app.include_router(jobs.router, prefix="/api/jobs", tags=["Job Management"])  # For async processing
app.include_router(logs.router, prefix="/api/logs", tags=["Log Streaming"])  # For real-time logs
app.include_router(terminal.router, tags=["Terminal"])  # Terminal interface
app.include_router(chat.router, prefix="/api", tags=["Chat"])  # Chat interface API

# Mount static files (updated path for new location)
static_dir = Path(__file__).parent.parent / "interfaces" / "web" / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global exception handler for unhandled errors.
    
    @param request: FastAPI request object
    @type request: Request
    @param exc: Exception that was raised
    @type exc: Exception
    @return: JSON error response
    @rtype: JSONResponse
    """
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "detail": str(exc) if app.debug else "An unexpected error occurred"
        }
    )


def main():
    """
    Main entry point for the application.
    """
    import uvicorn
    
    # Get settings for configuration
    try:
        settings = get_settings()
        host = getattr(settings, 'HOST', '0.0.0.0')
        port = getattr(settings, 'PORT', 8000)
        debug = getattr(settings, 'DEBUG', True)
    except Exception as e:
        logger.warning(f"Could not load settings, using defaults: {e}")
        host = '0.0.0.0'
        port = 8000
        debug = True
    
    logger.info(f"🌐 Starting server on {host}:{port}")
    uvicorn.run(
        "de_onderbuik_v3.app.main:app",
        host=host,
        port=port,
        reload=debug,
        log_level="info"
    )


if __name__ == "__main__":
    main()
