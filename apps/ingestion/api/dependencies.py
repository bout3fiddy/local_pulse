"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, etc.
"""

import logging
import os
from typing import AsyncGenerator

from asyncpg import Pool
from fastapi import HTTPException

from apps.ingestion.core.database import get_database_pool
from apps.ingestion.core.pipeline import PosterIngestionPipeline
from apps.ingestion.core.combined_processor import CombinedProcessor

logger = logging.getLogger(__name__)

# Global database pool (initialized on startup)
_db_pool: Pool = None
_ingestion_pipeline: PosterIngestionPipeline = None
_combined_processor: 'CombinedProcessor' = None


async def init_app_state():
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    global _db_pool, _ingestion_pipeline, _combined_processor

    logger.info("Initializing application state...")

    # Initialize database pool
    _db_pool = await get_database_pool()
    logger.info("✅ Database pool initialized")

    # Initialize ingestion pipeline (legacy /ingest endpoint)
    _ingestion_pipeline = PosterIngestionPipeline(
        db_pool=_db_pool,
        storage_dir=os.getenv("POSTER_STORAGE_DIR", "storage/posters"),
        similarity_threshold=float(os.getenv("SSCD_THRESHOLD", "0.90"))
    )
    logger.info("✅ Ingestion pipeline initialized")
    
    # Initialize combined processor (/upload endpoint with detection+vision)
    from dataclasses import dataclass
    
    @dataclass
    class CombinedConfig:
        database_url: str = os.getenv("DATABASE_URL", "")
        vision_model: str = os.getenv("MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025")
        vision_api_key: str = os.getenv("OPENROUTER_API_KEY")
        moondream_api_key: str = os.getenv("MOONDREAM_API_KEY")
        storage_dir: str = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
        similarity_threshold: float = float(os.getenv("SSCD_THRESHOLD", "0.90"))
        batch_size: int = 40
        gcs_bucket: str = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
    
    config = CombinedConfig()
    _combined_processor = CombinedProcessor(db_pool=_db_pool, config=config)
    logger.info("✅ Combined processor initialized (detection + vision)")


async def shutdown_app_state():
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    global _db_pool

    if _db_pool:
        await _db_pool.close()
        logger.info("✅ Database pool closed")


async def get_ingestion_pipeline() -> PosterIngestionPipeline:
    """
    Dependency injection for ingestion pipeline.

    Usage in routes:
        async def endpoint(pipeline = Depends(get_ingestion_pipeline)):
            result = await pipeline.ingest(...)
    """
    if _ingestion_pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Ingestion pipeline not initialized"
        )
    return _ingestion_pipeline


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    if _db_pool is None:
        raise HTTPException(
            status_code=503,
            detail="Database not connected"
        )
    return _db_pool


async def get_combined_processor() -> CombinedProcessor:
    """Dependency injection for combined processor."""
    if _combined_processor is None:
        raise HTTPException(
            status_code=503,
            detail="Combined processor not initialized"
        )
    return _combined_processor


