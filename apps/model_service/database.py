"""
Model Service Database Module

Handles pgvector similarity search for poster deduplication.
Uses shared database utilities for connection pooling.
"""

import logging
from typing import Optional

import numpy as np
from asyncpg import Pool

from apps.shared.database import DatabasePool, register_pgvector

logger = logging.getLogger(__name__)


class SimilarityRepository:
    """Repository for pgvector similarity search operations."""

    def __init__(self, pool: Pool):
        self._pool = pool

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
        async with self._pool.acquire() as conn:
            await register_pgvector(conn)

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

        return [
            {
                "poster_id": row["poster_id"],
                "similarity": float(row["similarity"]),
                "file_path": row["file_path"],
            }
            for row in rows
            if float(row["similarity"]) >= threshold
        ]


class DatabaseManager:
    """Database connection and query manager for model service."""

    def __init__(self, database_url: str):
        self._db_pool = DatabasePool(
            database_url=database_url,
            min_size=1,
            max_size=5,
            command_timeout=30.0,
            application_name="local_pulse_model_service",
        )
        self._repository: Optional[SimilarityRepository] = None

    async def initialize(self) -> None:
        """Initialize database connection pool."""
        await self._db_pool.initialize()
        self._repository = SimilarityRepository(self._db_pool.pool)

    async def close(self) -> None:
        """Close database connection pool."""
        await self._db_pool.close()
        self._repository = None

    async def find_similar_posters(
        self,
        embedding: np.ndarray,
        threshold: float = 0.90,
        top_n: int = 5,
    ) -> list[dict]:
        """Find similar posters using pgvector cosine similarity."""
        if self._repository is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")
        return await self._repository.find_similar_posters(embedding, threshold, top_n)

    async def health_check(self) -> bool:
        """Check database connectivity."""
        return await self._db_pool.health_check()
