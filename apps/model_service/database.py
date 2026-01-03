"""
Model Service Database Module

Handles pgvector similarity search for poster deduplication.
Uses shared database utilities for connection pooling.
"""

from __future__ import annotations

import logging

import numpy as np
from asyncpg import Pool

from apps.shared.database import DatabasePool, register_pgvector

logger = logging.getLogger(__name__)

DEFAULT_SIMILARITY_THRESHOLD = 0.90
DEFAULT_TOP_N = 5
DEFAULT_POOL_MIN_SIZE = 1
DEFAULT_POOL_MAX_SIZE = 5
DEFAULT_COMMAND_TIMEOUT = 30.0
DEFAULT_APPLICATION_NAME = "local_pulse_model_service"


class SimilarityRepository:
    """Repository for pgvector similarity search operations."""

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def _validate_embedding(self, embedding: np.ndarray, expected_dim: int | None) -> None:
        if embedding.ndim != 1:
            raise ValueError("Embedding must be a 1-dimensional vector")
        if expected_dim is not None and embedding.shape[0] != expected_dim:
            raise ValueError(
                f"Embedding dimension mismatch: expected {expected_dim}, got {embedding.shape[0]}"
            )
        if embedding.dtype.kind != "f":
            raise ValueError("Embedding dtype must be a floating type")
        if not np.isfinite(embedding).all():
            raise ValueError("Embedding contains non-finite values")

    async def find_similar_posters(
        self,
        embedding: np.ndarray,
        threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
        top_n: int = DEFAULT_TOP_N,
        *,
        expected_dim: int | None = None,
    ) -> list[dict[str, object]]:
        """
        Find similar posters using pgvector cosine similarity.

        @param embedding: Query embedding (960-dim normalized)
        @param threshold: Minimum similarity threshold
        @param top_n: Maximum number of results
        @return: List of {poster_id, similarity, file_path} dicts
        """
        self._validate_embedding(embedding, expected_dim)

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

    def __init__(self, database_url: str) -> None:
        self._db_pool = DatabasePool(
            database_url=database_url,
            min_size=DEFAULT_POOL_MIN_SIZE,
            max_size=DEFAULT_POOL_MAX_SIZE,
            command_timeout=DEFAULT_COMMAND_TIMEOUT,
            application_name=DEFAULT_APPLICATION_NAME,
        )
        self._repository: SimilarityRepository | None = None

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
        threshold: float = DEFAULT_SIMILARITY_THRESHOLD,
        top_n: int = DEFAULT_TOP_N,
        *,
        expected_dim: int | None = None,
    ) -> list[dict[str, object]]:
        """Find similar posters using pgvector cosine similarity."""
        if self._repository is None:
            raise RuntimeError("Database not initialized. Call initialize() first.")
        return await self._repository.find_similar_posters(
            embedding,
            threshold,
            top_n,
            expected_dim=expected_dim,
        )

    async def health_check(self) -> bool:
        """Check database connectivity."""
        return await self._db_pool.health_check()
