"""Tests for model service database repository."""

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from apps.model_service.database import SimilarityRepository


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
    pool.acquire.return_value = AsyncMock(
        __aenter__=AsyncMock(return_value=conn),
        __aexit__=AsyncMock(),
    )

    repository = SimilarityRepository(pool)
    embedding = np.array([0.1, 0.2], dtype=np.float32)

    with patch("apps.model_service.database.register_pgvector", new=AsyncMock()):
        results = await repository.find_similar_posters(embedding, threshold=0.9, top_n=5)

    assert len(results) == 1
    assert results[0]["poster_id"] == "1"
    assert results[0]["similarity"] >= 0.9


@pytest.mark.asyncio
async def test_find_similar_posters_raises_on_dim_mismatch() -> None:
    repository = SimilarityRepository(MagicMock())
    embedding = np.array([0.1, 0.2], dtype=np.float32)

    with pytest.raises(ValueError, match="dimension mismatch"):
        await repository.find_similar_posters(embedding, expected_dim=3)
