"""
Application State Management

Purpose:
    Lifecycle management for database pool and processors.

@summary: App state initialization and shutdown
"""

import logging

from asyncpg import Pool
from fastapi import HTTPException

from apps.ingestion.api.config import CombinedConfig
from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.ingestion.core.database import close_database_pool, get_database_pool
from apps.shared.supabase_client import get_supabase_client, get_supabase_url

logger = logging.getLogger(__name__)


class StateErrorMessages:
    """Centralized error messages for state management."""

    DB_NOT_CONNECTED = "Database not connected"
    COMBINED_PROCESSOR_NOT_INITIALIZED = "Combined processor not initialized"


# Global database pool (initialized on startup)
_db_pool: Pool | None = None
_combined_processor: CombinedProcessor | None = None
_owns_db_pool: bool = False


async def init_app_state(db_pool: Pool | None = None) -> None:
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    global _db_pool, _combined_processor, _owns_db_pool

    logger.info("Initializing application state...")

    # Initialize database pool
    if db_pool is None:
        _db_pool = await get_database_pool()
        _owns_db_pool = True
        logger.info("✅ Database pool initialized")
    else:
        _db_pool = db_pool
        _owns_db_pool = False
        logger.info("✅ Reusing externally managed database pool")

    # Initialize combined processor (/upload endpoint)
    config = CombinedConfig()
    _combined_processor = CombinedProcessor(db_pool=_db_pool, config=config)
    logger.info("✅ Stage 1 processor initialized (structured dedupe)")

    # Verify Supabase configuration
    try:
        url = get_supabase_url()
        _client = get_supabase_client()  # Initialize client to verify config
        logger.info(f"✅ Supabase client initialized for ingestion: {url}")
    except Exception as e:
        logger.error(f"❌ Failed to initialize Supabase client: {e}")
        raise RuntimeError("Supabase client initialization failed during app startup") from e


async def shutdown_app_state() -> None:
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    global _db_pool, _combined_processor, _owns_db_pool

    if _db_pool and _owns_db_pool:
        await close_database_pool()
        logger.info("✅ Database pool closed")

    _db_pool = None
    _combined_processor = None
    _owns_db_pool = False


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    if _db_pool is None:
        raise HTTPException(status_code=503, detail=StateErrorMessages.DB_NOT_CONNECTED)
    return _db_pool


async def get_combined_processor() -> CombinedProcessor:
    """Dependency injection for combined processor."""
    if _combined_processor is None:
        raise HTTPException(
            status_code=503, detail=StateErrorMessages.COMBINED_PROCESSOR_NOT_INITIALIZED
        )
    return _combined_processor
