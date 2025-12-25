"""
Model Service Database Module

Handles pgvector similarity search for poster deduplication.
"""

import logging
from typing import Optional

import asyncpg
import numpy as np
from pgvector.asyncpg import register_vector

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Database connection and query manager for model service."""

    def __init__(self, database_url: str):
        """
        Initialize database manager.

        @param database_url: PostgreSQL connection URL
        """
        self.database_url = database_url
        self._pool: Optional[asyncpg.Pool] = None

    async def initialize(self):
        """Initialize database connection pool."""
        if self._pool is not None:
            return

        logger.info("Initializing database connection pool...")

        # Parse connection string and add required settings
        connect_kwargs = {
            "dsn": self.database_url,
            "min_size": 1,
            "max_size": 5,
            "command_timeout": 30,
        }

        # Detect Supabase (uses pgbouncer) and disable statement caching
        if "supabase" in self.database_url.lower() or "pooler" in self.database_url.lower():
            connect_kwargs["statement_cache_size"] = 0
            logger.info("   Supabase detected - disabled statement caching")

        self._pool = await asyncpg.create_pool(**connect_kwargs)
        logger.info("Database pool initialized")

    async def close(self):
        """Close database connection pool."""
        if self._pool:
            await self._pool.close()
            self._pool = None
            logger.info("Database pool closed")

    async def find_similar_posters(
        self,
        embedding: np.ndarray,
        threshold: float = 0.90,
        top_n: int = 5,
    ) -> list[dict]:
        """
        Find similar posters using pgvector cosine similarity.

        @param embedding: Query embedding (960-dim normalized)
        @param threshold: Minimum similarity threshold
        @param top_n: Maximum number of results
        @return: List of {poster_id, similarity, file_path} dicts
        """
        if self._pool is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")

        async with self._pool.acquire() as conn:
            # Register pgvector type adapter
            await self._register_vector(conn)

            # Query using pgvector cosine distance operator
            # Note: <=> is cosine distance, so similarity = 1 - distance
            query = """
                SELECT
                    poster_id::text,
                    file_path,
                    1 - (embedding_mobilenet <=> $1::vector) as similarity
                FROM posters
                WHERE embedding_mobilenet IS NOT NULL
                ORDER BY embedding_mobilenet <=> $1::vector
                LIMIT $2
            """

            embedding_list = embedding.tolist()
            rows = await conn.fetch(query, embedding_list, top_n)

        # Filter by threshold and format results
        results = []
        for row in rows:
            similarity = float(row["similarity"])
            if similarity >= threshold:
                results.append(
                    {
                        "poster_id": row["poster_id"],
                        "similarity": similarity,
                        "file_path": row["file_path"],
                    }
                )

        return results

    async def _register_vector(self, conn: asyncpg.Connection):
        """Register pgvector type adapter for connection."""
        try:
            # Find which schema the vector type is in (Supabase uses 'extensions')
            vector_schema = await conn.fetchval(
                """
                SELECT n.nspname
                FROM pg_type t
                JOIN pg_namespace n ON n.oid = t.typnamespace
                WHERE t.typname = 'vector'
                LIMIT 1
            """
            )

            if vector_schema:
                await register_vector(conn, schema=vector_schema)
            else:
                await register_vector(conn)
        except Exception as e:
            logger.warning(f"Failed to register pgvector adapter: {e}")
            # Continue anyway - some queries may still work

    async def health_check(self) -> bool:
        """Check database connectivity."""
        if self._pool is None:
            return False

        try:
            async with self._pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            return True
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return False
