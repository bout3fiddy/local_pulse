"""Tests for model service database repository."""

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from apps.model_service.database import DatabaseManager, SimilarityRepository

EMBEDDING_VALUES = np.array([0.1, 0.2], dtype=np.float32)
INVALID_EMBEDDING = np.array([[0.1, 0.2]], dtype=np.float32)
INT_EMBEDDING = np.array([1, 2], dtype=np.int32)
NAN_EMBEDDING = np.array([np.nan], dtype=np.float32)
EXPECTED_DIM = 2
ZERO_DIM = 0
LOW_SIMILARITY = 0.5
DATABASE_URL = "postgresql://user:pass@host/db"


@pytest.mark.asyncio
async def test_find_similar_posters_respects_threshold() -> None:
    pool = MagicMock()
    conn = MagicMock()
    conn.fetch = AsyncMock(
        return_value=[
            {"poster_id": "1", "file_path": "/path/1", "similarity": 0.95},
            {"poster_id": "2", "file_path": "/path/2", "similarity": 0.80},
        ]
    )
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    repository = SimilarityRepository(pool)
    embedding = EMBEDDING_VALUES

    with patch("apps.model_service.database.register_pgvector", new=AsyncMock()):
        results = await repository.find_similar_posters(
            embedding,
            threshold=0.9,
            top_n=5,
            embedding_model="mobilenet_v1",
        )

    assert len(results) == 1
    assert results[0]["poster_id"] == "1"
    assert results[0]["similarity"] >= 0.9
    assert conn.fetch.call_args is not None
    query = conn.fetch.call_args.args[0]
    assert "status != 'rejected'" in query
    assert "status != 'failed'" in query
    assert "embedding_model" in query
    args = conn.fetch.call_args.args[1:]
    assert args[1] == "mobilenet_v1"
    assert args[2] == 5


@pytest.mark.asyncio
async def test_find_similar_posters_raises_on_dim_mismatch() -> None:
    repository = SimilarityRepository(MagicMock())
    embedding = EMBEDDING_VALUES

    with pytest.raises(ValueError, match="dimension mismatch"):
        await repository.find_similar_posters(embedding, expected_dim=3)


def test_validate_embedding_rejects_non_1d() -> None:
    repository = SimilarityRepository(MagicMock())

    with pytest.raises(ValueError, match="1-dimensional"):
        repository._validate_embedding(INVALID_EMBEDDING, expected_dim=None)


def test_validate_embedding_rejects_non_float() -> None:
    repository = SimilarityRepository(MagicMock())

    with pytest.raises(ValueError, match="floating"):
        repository._validate_embedding(INT_EMBEDDING, expected_dim=None)


def test_validate_embedding_rejects_non_finite() -> None:
    repository = SimilarityRepository(MagicMock())

    with pytest.raises(ValueError, match="non-finite"):
        repository._validate_embedding(NAN_EMBEDDING, expected_dim=None)


@pytest.mark.asyncio
async def test_validate_similarity_operator_skips_zero_norm() -> None:
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = MagicMock()
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    repository = SimilarityRepository(pool)

    await repository.validate_similarity_operator(ZERO_DIM)


@pytest.mark.asyncio
async def test_validate_similarity_operator_warns_on_low_similarity() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=LOW_SIMILARITY)
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    repository = SimilarityRepository(pool)

    with patch("apps.model_service.database.register_pgvector", new=AsyncMock()):
        await repository.validate_similarity_operator(EXPECTED_DIM)


@pytest.mark.asyncio
async def test_validate_similarity_operator_handles_none_result() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=None)
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context

    repository = SimilarityRepository(pool)

    with patch("apps.model_service.database.register_pgvector", new=AsyncMock()):
        await repository.validate_similarity_operator(EXPECTED_DIM)


@pytest.mark.asyncio
async def test_database_manager_initialize_sets_repository() -> None:
    manager = DatabaseManager(DATABASE_URL)
    manager._db_pool.initialize = AsyncMock()
    manager._db_pool._pool = MagicMock()

    with patch.object(SimilarityRepository, "validate_similarity_operator", new=AsyncMock()):
        await manager.initialize(expected_dim=EXPECTED_DIM)

    assert manager._repository is not None


@pytest.mark.asyncio
async def test_database_manager_initialize_logs_validation_warning() -> None:
    manager = DatabaseManager(DATABASE_URL)
    manager._db_pool.initialize = AsyncMock()
    manager._db_pool._pool = MagicMock()

    with patch.object(
        SimilarityRepository,
        "validate_similarity_operator",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        await manager.initialize(expected_dim=EXPECTED_DIM)


@pytest.mark.asyncio
async def test_database_manager_find_similar_requires_init() -> None:
    manager = DatabaseManager(DATABASE_URL)

    with pytest.raises(RuntimeError, match="not initialized"):
        await manager.find_similar_posters(EMBEDDING_VALUES)


@pytest.mark.asyncio
async def test_database_manager_close_clears_repository() -> None:
    manager = DatabaseManager(DATABASE_URL)
    manager._db_pool.close = AsyncMock()
    manager._repository = MagicMock()

    await manager.close()

    assert manager._repository is None


@pytest.mark.asyncio
async def test_database_manager_health_check_delegates() -> None:
    manager = DatabaseManager(DATABASE_URL)
    manager._db_pool.health_check = AsyncMock(return_value=True)

    assert await manager.health_check() is True
