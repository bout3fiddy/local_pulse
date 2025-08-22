"""
Main application entry point for Local Pulse WhatsApp integration.

This module initializes the FastAPI application, sets up routing,
and handles application startup and shutdown lifecycle.
"""

import logging
import atexit
from contextlib import asynccontextmanager
from fastapi import FastAPI

from .api.router import router
from .api.endpoints import health_check
from .core.deployment import setup_deployment_environment, cleanup_deployment_temp_files

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Setup deployment environment and store temp file reference for cleanup
_deployment_auth_file = setup_deployment_environment()

# Register cleanup function for graceful shutdown
def cleanup_on_exit():
    """Clean up deployment temporary files on application exit."""
    cleanup_deployment_temp_files(_deployment_auth_file)

atexit.register(cleanup_on_exit)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan event handler."""
    # Startup
    logger.info("🚀 Local Pulse WhatsApp Bot starting up...")
    logger.info("✅ Application initialized successfully")
    
    yield
    
    # Shutdown
    logger.info("🛑 Local Pulse WhatsApp Bot shutting down...")
    cleanup_deployment_temp_files(_deployment_auth_file)
    logger.info("✅ Application shutdown complete")


# Initialize FastAPI application with lifespan handler
app = FastAPI(
    title="Local Pulse WhatsApp Bot",
    description="Receives event posters from WhatsApp and extracts event data.",
    version="1.0.0",
    lifespan=lifespan
)

# Include API routes
app.include_router(router)