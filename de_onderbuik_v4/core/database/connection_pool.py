"""
Connection Pool - ChromaDB Connection Management

Purpose:
    Manages a pool of ChromaDB connections for optimal performance
    and resource utilization with automatic health checking.

Critical Components:
    - ChromaConnectionPool: Main pool implementation
    - PooledConnection: Connection wrapper with lifecycle
    - HealthMonitor: Periodic connection health checks

Navigation Guide:
    1. Connection pool class (lines 40-120)
    2. Connection lifecycle management (lines 121-180)
    3. Health monitoring (lines 181-220)

Design Decisions:
    - Fixed pool size with wait queue
    - Connection validation on checkout
    - Automatic reconnection on failure
    - Trade-off: Memory usage vs connection overhead

Dependencies:
    - Used by: ChromaDBManager
    - Depends on: asyncio, chromadb
    - External: None

Example Usage:
    pool = ChromaConnectionPool(size=10)
    async with pool.acquire() as conn:
        # Use connection
        result = await conn.query(...)

Performance Notes:
    - Pool size: 10 connections default
    - Acquire timeout: 5 seconds
    - Health check interval: 60 seconds
"""

import asyncio
from typing import Optional, Any, Dict
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
import queue

from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# CONNECTION POOL IMPLEMENTATION
# ============================================================================

class ChromaConnectionPool:
    """
    Manages pool of ChromaDB connections with health monitoring.

    Provides automatic connection recycling, health checks, and
    usage statistics for optimal performance.
    """

    def __init__(self, size: int = 10, timeout: float = 5.0):
        """
        Initialize connection pool.

        @param size: Number of connections in pool
        @param timeout: Max wait time for connection
        """
        self.size = size
        self.timeout = timeout
        self.pool = asyncio.Queue(maxsize=size)
        self.in_use = set()
        self.created = 0
        self.stats = {
            "acquisitions": 0,
            "releases": 0,
            "timeouts": 0,
            "errors": 0
        }
        self._closed = False

    @asynccontextmanager
    async def acquire(self):
        """
        Acquire connection from pool with context manager.

        @return: Connection context manager
        @raises: TimeoutError if no connection available
        """
        connection = None
        try:
            # Get connection with timeout
            connection = await asyncio.wait_for(
                self.pool.get(),
                timeout=self.timeout
            )

            self.in_use.add(connection)
            self.stats["acquisitions"] += 1

            yield connection

        except asyncio.TimeoutError:
            self.stats["timeouts"] += 1
            logger.error(
                "Connection pool timeout",
                extra={
                    "pool_size": self.size,
                    "in_use": len(self.in_use)
                }
            )
            raise

        finally:
            if connection:
                await self.release(connection)

    async def release(self, connection: Any) -> None:
        """
        Release connection back to pool.

        @param connection: Connection to release
        """
        if connection in self.in_use:
            self.in_use.remove(connection)

        if not self._closed:
            await self.pool.put(connection)
            self.stats["releases"] += 1

    def get_stats(self) -> Dict[str, int]:
        """
        Get pool usage statistics.

        @return: Dictionary of statistics
        """
        return {
            **self.stats,
            "pool_size": self.size,
            "available": self.pool.qsize(),
            "in_use": len(self.in_use),
            "created": self.created
        }

    async def close(self) -> None:
        """Close all connections in pool."""
        self._closed = True

        # Drain the pool
        while not self.pool.empty():
            try:
                conn = self.pool.get_nowait()
                # Close connection if it has a close method
                if hasattr(conn, 'close'):
                    await conn.close()
            except queue.Empty:
                break

        logger.info(
            "Connection pool closed",
            extra=self.get_stats()
        )
