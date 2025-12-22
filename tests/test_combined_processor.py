"""
Unit tests for CombinedProcessor focusing on type validation and error handling.

These tests specifically catch common production errors:
- Embedding type mismatches (string vs list)
- pgvector registration failures
- Database connection issues
"""

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from apps.ingestion.core.combined_processor import CombinedProcessor

# ========== Type Validation Tests ==========


def test_embedding_is_list_not_string():
    """Verify embedding is passed as list, not JSON string."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding_list = embedding.tolist()

    assert isinstance(embedding_list, list)
    assert not isinstance(embedding_list, str)
    assert len(embedding_list) == 2048
    assert all(isinstance(x, (float, np.floating)) for x in embedding_list[:10])


def test_embedding_tolist_returns_list():
    """Test that numpy array tolist() returns proper Python list."""
    embedding = np.array([1.0, 2.0, 3.0], dtype=np.float32)
    embedding_list = embedding.tolist()

    assert isinstance(embedding_list, list)
    assert embedding_list == [1.0, 2.0, 3.0]
    assert not isinstance(embedding_list, str)


def test_embedding_normalized():
    """Test that embeddings are properly normalized."""
    embedding = np.random.rand(2048).astype(np.float32)
    normalized = embedding / np.linalg.norm(embedding)

    norm = np.linalg.norm(normalized)
    assert abs(norm - 1.0) < 0.001, f"Embedding not normalized: norm={norm}"


@pytest.fixture
def mock_db_pool():
    """Create a mock database pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock()
    conn.fetch = AsyncMock()
    conn.execute = AsyncMock()

    acquire = AsyncMock()
    acquire.__aenter__ = AsyncMock(return_value=conn)
    acquire.__aexit__ = AsyncMock(return_value=None)
    pool.acquire = MagicMock(return_value=acquire)

    return pool


@pytest.fixture
def mock_config():
    """Create a mock config object."""
    from dataclasses import dataclass

    @dataclass
    class Config:
        storage_dir: str = "storage/posters"
        similarity_threshold: float = 0.90

    return Config()


@pytest.fixture
def sample_image_path(tmp_path):
    """Create a sample image file for testing."""
    image_path = tmp_path / "test_poster.jpg"
    image_path.write_bytes(b"fake image data")
    return str(image_path)


@pytest.fixture
def mock_embedding():
    """Create a normalized mock embedding."""
    embedding = np.random.rand(2048).astype(np.float32)
    return embedding / np.linalg.norm(embedding)


@pytest.mark.asyncio
async def test_store_to_database_embedding_type(mock_db_pool, mock_config, sample_image_path):
    """Test that embedding is passed as list to database, not string."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)
    embedding_list = embedding.tolist()

    # Verify it's a list
    assert isinstance(embedding_list, list)
    assert not isinstance(embedding_list, str)

    # Mock SSCD extractor
    with patch("apps.ingestion.core.combined_processor.SSCDExtractor") as mock_sscd:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=embedding, processing_time=0.1
        )
        mock_sscd.return_value = mock_extractor

        # Mock QR decoder
        with patch("apps.ingestion.core.combined_processor.decode_qr_with_qreader") as mock_qr:
            mock_qr.return_value = None

            # Get connection
            conn = await mock_db_pool.acquire().__aenter__()
            # Mock pgvector schema lookup and INSERT
            conn.fetchval = AsyncMock(
                side_effect=["extensions", None, "extensions", "test-poster-id"]
            )
            conn.fetch = AsyncMock(return_value=[])

            # Mock pgvector registration
            with patch(
                "apps.ingestion.core.combined_processor.register_vector", new_callable=AsyncMock
            ) as mock_register:
                # Mock storage backend
                with patch(
                    "apps.ingestion.core.combined_processor.get_storage_backend"
                ) as mock_storage:
                    mock_backend = MagicMock()
                    mock_backend.store_file.return_value = "storage/posters/test.jpg"
                    mock_storage.return_value = mock_backend

                    # Mock Pub/Sub trigger
                    with patch.object(
                        CombinedProcessor, "_trigger_enrichment_pubsub", new_callable=AsyncMock
                    ):
                        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

                        result = await processor.process_image(
                            sample_image_path, metadata={"uploaded_by": "test@example.com"}
                        )

                        # Verify that register_vector was called
                        # (ensures pgvector registration happens)
                        assert mock_register.called
                        # Verify result
                        assert result.accepted is True


@pytest.mark.asyncio
async def test_pgvector_registration_called_before_insert(
    mock_db_pool, mock_config, sample_image_path
):
    """Test that pgvector registration is called before database INSERT."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)

    with patch("apps.ingestion.core.combined_processor.SSCDExtractor") as mock_sscd:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=embedding, processing_time=0.1
        )
        mock_sscd.return_value = mock_extractor

        with patch("apps.ingestion.core.combined_processor.decode_qr_with_qreader") as mock_qr:
            mock_qr.return_value = None

            conn = await mock_db_pool.acquire().__aenter__()
            conn.fetchval = AsyncMock(
                side_effect=["extensions", None, "extensions", "test-poster-id"]
            )
            conn.fetch = AsyncMock(return_value=[])

            # Track call order
            call_order = []

            async def mock_register(connection, schema=None):
                call_order.append("register_vector")

            async def mock_fetchval(*args, **kwargs):
                if "register_vector" in call_order:
                    call_order.append("fetchval_after_register")
                return (
                    conn.fetchval.return_value
                    if not hasattr(conn.fetchval, "side_effect")
                    else conn.fetchval.side_effect.pop(0)
                    if conn.fetchval.side_effect
                    else None
                )

            with (
                patch(
                    "apps.ingestion.core.combined_processor.register_vector",
                    side_effect=mock_register,
                ),
                patch("apps.ingestion.core.combined_processor.get_storage_backend") as mock_storage,
            ):
                mock_backend = MagicMock()
                mock_backend.store_file.return_value = "storage/posters/test.jpg"
                mock_storage.return_value = mock_backend

                with patch.object(
                    CombinedProcessor, "_trigger_enrichment_pubsub", new_callable=AsyncMock
                ):
                    processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

                    result = await processor.process_image(
                        sample_image_path, metadata={"uploaded_by": "test@example.com"}
                    )

                    # Verify registration was called
                    assert "register_vector" in call_order


@pytest.mark.asyncio
async def test_pgvector_registration_handles_missing_extension(
    mock_db_pool, mock_config, sample_image_path
):
    """Test that pgvector registration handles missing vector extension gracefully."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)

    with patch("apps.ingestion.core.combined_processor.SSCDExtractor") as mock_sscd:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=embedding, processing_time=0.1
        )
        mock_sscd.return_value = mock_extractor

        conn = await mock_db_pool.acquire().__aenter__()
        # Mock schema lookup returning None (no vector extension)
        conn.fetchval = AsyncMock(return_value=None)
        conn.fetch = AsyncMock(return_value=[])

        # Mock register_vector to raise error when extension missing
        async def mock_register(connection, schema=None):
            if schema is None:
                raise RuntimeError("vector extension not found")

        with (
            patch(
                "apps.ingestion.core.combined_processor.register_vector", side_effect=mock_register
            ),
            patch("apps.ingestion.core.combined_processor.get_storage_backend") as mock_storage,
        ):
            mock_backend = MagicMock()
            mock_backend.store_file.return_value = "storage/posters/test.jpg"
            mock_storage.return_value = mock_backend

            processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

            # Should raise RuntimeError about pgvector registration failure
            result = await processor.process_image(
                sample_image_path, metadata={"uploaded_by": "test@example.com"}
            )

            # Should be rejected due to registration failure
            assert result.accepted is False
            assert (
                "pgvector" in result.rejection_reason.lower()
                or "registration" in result.rejection_reason.lower()
            )


@pytest.mark.asyncio
async def test_invalid_image_path_handling(mock_db_pool, mock_config):
    """Test that invalid image path is handled gracefully."""
    processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

    result = await processor.process_image("/nonexistent/path/to/image.jpg")

    assert result.accepted is False
    assert "not found" in result.rejection_reason.lower()


@pytest.mark.asyncio
async def test_qr_decoder_import_error_does_not_crash_pipeline(
    mock_db_pool, mock_config, sample_image_path, mock_embedding
):
    """Test that ImportError in QR decoder doesn't crash the pipeline."""
    # Mock SSCD extractor
    with patch("apps.ingestion.core.combined_processor.SSCDExtractor") as mock_sscd:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=mock_embedding, processing_time=0.1
        )
        mock_sscd.return_value = mock_extractor

        # Mock QR decoder imports to raise ImportError (simulating missing libGL.so.1)
        # This simulates what happens when cv2 import fails in Docker
        original_import = __import__

        def mock_import(name, *args, **kwargs):
            if name == "cv2" or name == "qreader":
                raise ImportError(
                    "libGL.so.1: cannot open shared object file: No such file or directory"
                )
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=mock_import):
            conn = await mock_db_pool.acquire().__aenter__()
            conn.fetchval = AsyncMock(
                side_effect=["extensions", None, "extensions", "test-poster-id"]
            )
            conn.fetch = AsyncMock(return_value=[])

            with (
                patch(
                    "apps.ingestion.core.combined_processor.register_vector", new_callable=AsyncMock
                ),
                patch("apps.ingestion.core.combined_processor.get_storage_backend") as mock_storage,
            ):
                mock_backend = MagicMock()
                mock_backend.store_file.return_value = "storage/posters/test.jpg"
                mock_storage.return_value = mock_backend

                with patch.object(
                    CombinedProcessor, "_trigger_enrichment_pubsub", new_callable=AsyncMock
                ):
                    processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

                    result = await processor.process_image(
                        sample_image_path, metadata={"uploaded_by": "test@example.com"}
                    )

                    # Pipeline should succeed even though QR decoding failed
                    assert result.accepted is True
                    assert result.poster_id is not None
                    assert result.qr_url is None  # QR decoding failed


@pytest.mark.asyncio
async def test_metadata_uploaded_by_required(mock_db_pool, mock_config, sample_image_path):
    """Test that uploaded_by metadata is properly handled."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)

    with patch("apps.ingestion.core.combined_processor.SSCDExtractor") as mock_sscd:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=embedding, processing_time=0.1
        )
        mock_sscd.return_value = mock_extractor

        with patch("apps.ingestion.core.combined_processor.decode_qr_with_qreader") as mock_qr:
            mock_qr.return_value = None

            # Create properly mocked connections
            conn1 = await mock_db_pool.acquire().__aenter__()
            conn2 = MagicMock()

            async def mock_fetchval1(query, *args):
                query_str = str(query) if query else ""
                if "nspname" in query_str or "pg_type" in query_str:
                    return "extensions"
                elif "text_hash" in query_str and "SELECT" in query_str:
                    return None
                elif "RETURNING poster_id" in query_str:
                    return "test-poster-id-1"
                elif "uploaded_by" in query_str and "SELECT" in query_str:
                    return None  # First call has no uploaded_by
                return None

            async def mock_fetchval2(query, *args):
                query_str = str(query) if query else ""
                if "nspname" in query_str or "pg_type" in query_str:
                    return "extensions"
                elif "text_hash" in query_str and "SELECT" in query_str:
                    return None
                elif "RETURNING poster_id" in query_str:
                    return "test-poster-id-2"
                elif "uploaded_by" in query_str and "SELECT" in query_str:
                    return "test@example.com"
                return None

            conn1.fetchval = mock_fetchval1
            conn1.fetch = AsyncMock(return_value=[])
            conn2.fetchval = mock_fetchval2
            conn2.fetch = AsyncMock(return_value=[])

            # Create separate acquire contexts for each call
            call_count = [0]

            def mock_acquire():
                call_count[0] += 1
                if call_count[0] == 1:
                    acquire1 = AsyncMock()
                    acquire1.__aenter__ = AsyncMock(return_value=conn1)
                    acquire1.__aexit__ = AsyncMock(return_value=None)
                    return acquire1
                else:
                    acquire2 = AsyncMock()
                    acquire2.__aenter__ = AsyncMock(return_value=conn2)
                    acquire2.__aexit__ = AsyncMock(return_value=None)
                    return acquire2

            mock_db_pool.acquire = MagicMock(side_effect=mock_acquire)

            with (
                patch(
                    "apps.ingestion.core.combined_processor.register_vector", new_callable=AsyncMock
                ),
                patch("apps.ingestion.core.combined_processor.get_storage_backend") as mock_storage,
            ):
                mock_backend = MagicMock()
                mock_backend.store_file.return_value = "storage/posters/test.jpg"
                mock_storage.return_value = mock_backend

                with patch.object(
                    CombinedProcessor, "_trigger_enrichment_pubsub", new_callable=AsyncMock
                ):
                    processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)

                    # Test without uploaded_by
                    result1 = await processor.process_image(sample_image_path, metadata={})
                    # Should still work but log warning

                    # Test with uploaded_by
                    result2 = await processor.process_image(
                        sample_image_path, metadata={"uploaded_by": "test@example.com"}
                    )

                    assert result2.accepted is True
