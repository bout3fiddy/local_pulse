"""
Enrichment Worker - Main Service

Purpose:
    Background worker that continuously polls for pending posters,
    runs enrichment pipeline, and stores results in database.

Workflow:
    1. Poll database for posters with status='pending_enrichment'
    2. Lock rows using FOR UPDATE SKIP LOCKED (prevents concurrent processing)
    3. Read cropped poster from file system
    4. Run enrichment pipeline (vision analysis + API enrichment)
    5. Store results in database (events, entities tables)
    6. Update poster status to 'enriched' or 'failed'
    7. Sleep for polling_interval and repeat

Design Decisions:
    - Uses SKIP LOCKED to allow multiple workers without conflicts
    - Processes in small batches to prevent memory issues
    - Comprehensive error handling with graceful degradation
    - Rich logging for monitoring and debugging
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import asyncpg
from dotenv import load_dotenv

from apps.enrichment_worker.config import load_config

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


class EnrichmentWorker:
    """
    Background worker for poster enrichment.
    
    Polls database for pending posters and runs enrichment pipeline.
    """
    
    def __init__(self, config):
        """
        Initialize enrichment worker.
        
        @param config: WorkerConfig instance
        """
        self.config = config
        self.db_pool: Optional[asyncpg.Pool] = None
        self.stats = {
            'total_processed': 0,
            'successful': 0,
            'failed': 0,
            'total_processing_time': 0.0
        }
        
        logger.info("🔧 Enrichment worker initialized")
        logger.info(f"   Polling interval: {config.polling_interval}s")
        logger.info(f"   Batch size: {config.batch_size}")
        logger.info(f"   Storage dir: {config.storage_dir}")
    
    async def initialize(self):
        """Initialize database connection and enrichment pipeline."""
        # Initialize database pool
        logger.info("📊 Connecting to database...")
        self.db_pool = await asyncpg.create_pool(
            self.config.database_url,
            min_size=1,
            max_size=5,
            command_timeout=60
        )
        
        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        logger.info("✅ Enrichment worker ready")
    
    async def shutdown(self):
        """Cleanup resources."""
        if self.db_pool:
            await self.db_pool.close()
            logger.info("✅ Database connection closed")
    
    async def fetch_pending_posters(self) -> list[dict]:
        """
        Fetch pending posters from database using SKIP LOCKED.
        
        @return: List of poster records
        """
        query = """
            SELECT poster_id, file_path, processing_date
            FROM posters
            WHERE status = 'pending_enrichment'
            ORDER BY processing_date ASC
            LIMIT $1
            FOR UPDATE SKIP LOCKED
        """
        
        async with self.db_pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(query, self.config.batch_size)
                return [dict(row) for row in rows]
    
    async def mark_failed(self, poster_id: str, error_message: str):
        """
        Mark poster as failed in database.
        
        @param poster_id: Poster UUID
        @param error_message: Error description
        """
        try:
            async with self.db_pool.acquire() as conn:
                await conn.execute("""
                    UPDATE posters
                    SET status = 'failed', failed_reason = $2
                    WHERE poster_id = $1
                """, poster_id, error_message[:500])  # Limit error message length
            
            logger.info(f"⚠️  Marked poster_id={poster_id} as failed")
            
        except Exception as e:
            logger.error(f"❌ Failed to mark poster as failed: {e}")

