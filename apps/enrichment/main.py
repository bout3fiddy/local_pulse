"""
Enrichment Worker - Main Service

Purpose:
    Background worker that manages database lifecycle and coordinates
    enrichment pipeline execution.

Workflow:
    1. Initialize database connection pool
    2. Provide access to database pool for EnrichmentService
    3. Handle graceful shutdown of database connections

Design Decisions:
    - SRP: Worker only handles lifecycle management
    - DIP: Uses PosterRepository for database operations
    - Database operations delegated to repository layer
"""

import logging
import sys
from typing import TYPE_CHECKING, Any, Optional

import asyncpg
from dotenv import load_dotenv

from apps.enrichment.repositories.poster_repository import PosterRepository

if TYPE_CHECKING:
    from apps.enrichment.config import WorkerConfig

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger(__name__)

# Database pool configuration constants
DB_POOL_MIN_SIZE = 1
DB_POOL_MAX_SIZE = 5
DB_COMMAND_TIMEOUT_SECONDS = 60


class EnrichmentWorker:
    """
    Background worker for poster enrichment lifecycle management.

    Manages database connection pool and provides access to repositories.
    Business logic is delegated to EnrichmentService.
    """

    def __init__(
        self,
        config: "WorkerConfig",
        poster_repository: Optional[PosterRepository] = None,
    ) -> None:
        """
        Initialize enrichment worker.

        @param config: WorkerConfig instance
        @type config: WorkerConfig
        @param poster_repository: Optional injected PosterRepository for DI
        @type poster_repository: PosterRepository | None
        """
        self.config = config
        self.db_pool: Optional[asyncpg.Pool] = None
        self._poster_repository: Optional[PosterRepository] = poster_repository
        self.stats: dict[str, Any] = {
            "total_processed": 0,
            "successful": 0,
            "failed": 0,
            "total_processing_time": 0.0,
        }

        logger.info("Enrichment worker initialized")
        logger.info(f"   Polling interval: {config.polling_interval}s")
        logger.info(f"   Batch size: {config.batch_size}")
        logger.info(f"   Storage dir: {config.storage_dir}")

    @property
    def poster_repository(self) -> PosterRepository:
        """
        Get the poster repository instance.

        @return: PosterRepository for poster database operations
        @rtype: PosterRepository
        @raises RuntimeError: If worker not initialized (db_pool is None)
        """
        if self.db_pool is None:
            raise RuntimeError("Worker not initialized - call initialize() first")

        if self._poster_repository is None:
            self._poster_repository = PosterRepository(self.db_pool)

        return self._poster_repository

    async def initialize(self) -> None:
        """Initialize database connection pool."""
        logger.info("Connecting to database...")
        self.db_pool = await asyncpg.create_pool(
            self.config.database_url,
            min_size=DB_POOL_MIN_SIZE,
            max_size=DB_POOL_MAX_SIZE,
            command_timeout=DB_COMMAND_TIMEOUT_SECONDS,
        )

        # Test connection
        async with self.db_pool.acquire() as conn:
            version = await conn.fetchval("SELECT version()")
            logger.info(f"Database connected: {version.split()[0:2]}")

        logger.info("Enrichment worker ready")

    async def shutdown(self) -> None:
        """Cleanup database connection pool."""
        if self.db_pool:
            await self.db_pool.close()
            self._poster_repository = None
            logger.info("Database connection closed")
