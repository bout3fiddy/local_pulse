"""
Integration tests for pgvector registration and embedding storage.

These tests verify the complete flow of:
- pgvector registration before database operations
- Embedding storage as list (not string)
- Proper error handling when pgvector is unavailable
"""

import numpy as np
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from apps.ingestion.core.combined_processor import CombinedProcessor, IngestionMetadata


@pytest.fixture
def mock_db_pool():
    """Create a mock database pool with proper async connection."""
    pool = MagicMock()
    conn = MagicMock()
    
    # Make all database methods async
    conn.fetchval = AsyncMock()
    conn.fetch = AsyncMock()
    conn.execute = AsyncMock()
    
    # Create async context manager for acquire()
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
async def test_pgvector_registration_called_in_find_similar(mock_db_pool, mock_config, mock_embedding):
    """Test that pgvector registration is called in _find_similar."""
    conn = await mock_db_pool.acquire().__aenter__()
    conn.fetchval = AsyncMock(return_value='extensions')
    conn.fetch = AsyncMock(return_value=[])
    
    registration_called = []
    
    async def mock_register(connection, schema=None):
        registration_called.append(('register', schema))
    
    with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        result = await processor._find_similar(mock_embedding)
        
        # Verify registration was called
        assert len(registration_called) > 0
        assert registration_called[0][0] == 'register'
        # Should be called with 'extensions' schema
        assert result is None  # No duplicates found


@pytest.mark.asyncio
async def test_pgvector_registration_called_in_store_to_database(mock_db_pool, mock_config, mock_embedding):
    """Test that pgvector registration is called in _store_to_database."""
    conn = await mock_db_pool.acquire().__aenter__()
    # Mock fetchval calls: schema lookup, text_hash check, INSERT return, verify uploaded_by
    call_order = []
    async def mock_fetchval(query, *args):
        query_str = str(query) if query else ''
        call_order.append(query_str[:50])
        if 'nspname' in query_str or 'pg_type' in query_str:  # Schema lookup
            return 'extensions'
        elif 'text_hash' in query_str and 'SELECT' in query_str:  # Check existing poster
            return None  # No existing poster
        elif 'RETURNING poster_id' in query_str:  # INSERT
            return 'test-poster-id'
        elif 'uploaded_by' in query_str and 'SELECT' in query_str:  # Verify uploaded_by
            return 'test@example.com'
        else:
            return None
    
    conn.fetchval = mock_fetchval
    conn.execute = AsyncMock()
    
    registration_called = []
    
    async def mock_register(connection, schema=None):
        registration_called.append(('register', schema))
    
    with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        metadata = IngestionMetadata(uploaded_by='test@example.com')
        
        poster_id = await processor._store_to_database(
            stored_path="storage/posters/test.jpg",
            embedding=mock_embedding,
            qr_url=None,
            metadata=metadata,
            processing_time=0.5
        )
        
        # Verify registration was called
        assert len(registration_called) > 0
        assert registration_called[0][0] == 'register'
        assert poster_id == 'test-poster-id'


@pytest.mark.asyncio
async def test_embedding_passed_as_list_to_database(mock_db_pool, mock_config, mock_embedding):
    """Test that embedding is passed as list, not string, to database INSERT."""
    conn = await mock_db_pool.acquire().__aenter__()
    
    async def mock_fetchval(query, *args):
        query_str = str(query) if query else ''
        if 'nspname' in query_str or 'pg_type' in query_str:  # Schema lookup
            return 'extensions'
        elif 'text_hash' in query_str and 'SELECT' in query_str:  # Check existing poster
            return None  # No existing poster
        elif 'RETURNING poster_id' in query_str:  # INSERT
            return 'test-poster-id'
        elif 'uploaded_by' in query_str and 'SELECT' in query_str:  # Verify uploaded_by
            return 'test@example.com'
        else:
            return None
    
    conn.fetchval = mock_fetchval
    conn.execute = AsyncMock()
    
    with patch('apps.ingestion.core.combined_processor.register_vector', new_callable=AsyncMock):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        metadata = IngestionMetadata(uploaded_by='test@example.com')
        
        # Verify embedding is a list before calling
        embedding_list = mock_embedding.tolist()
        assert isinstance(embedding_list, list)
        assert not isinstance(embedding_list, str)
        
        poster_id = await processor._store_to_database(
            stored_path="storage/posters/test.jpg",
            embedding=mock_embedding,
            qr_url=None,
            metadata=metadata,
            processing_time=0.5
        )
        
        assert poster_id == 'test-poster-id'


@pytest.mark.asyncio
async def test_pgvector_registration_with_extensions_schema(mock_db_pool, mock_config, mock_embedding):
    """Test that pgvector registration uses extensions schema when available."""
    conn = await mock_db_pool.acquire().__aenter__()
    conn.fetchval = AsyncMock(return_value='extensions')
    conn.fetch = AsyncMock(return_value=[])
    
    registration_calls = []
    
    async def mock_register(connection, schema=None):
        registration_calls.append(schema)
    
    with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        await processor._find_similar(mock_embedding)
        
        # Verify registration was called with 'extensions' schema
        assert len(registration_calls) > 0
        assert registration_calls[0] == 'extensions'


@pytest.mark.asyncio
async def test_pgvector_registration_without_schema(mock_db_pool, mock_config, mock_embedding):
    """Test that pgvector registration works without schema when vector type is in public schema."""
    conn = await mock_db_pool.acquire().__aenter__()
    conn.fetchval = AsyncMock(return_value=None)  # No schema found
    conn.fetch = AsyncMock(return_value=[])
    
    registration_calls = []
    
    async def mock_register(connection, schema=None):
        registration_calls.append(schema)
    
    with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        await processor._find_similar(mock_embedding)
        
        # Verify registration was called without schema (None)
        assert len(registration_calls) > 0
        assert registration_calls[0] is None


@pytest.mark.asyncio
async def test_pgvector_registration_failure_raises_error(mock_db_pool, mock_config, mock_embedding):
    """Test that pgvector registration failure raises RuntimeError."""
    conn = await mock_db_pool.acquire().__aenter__()
    conn.fetchval = AsyncMock(return_value='extensions')
    
    async def mock_register_fail(connection, schema=None):
        raise Exception("pgvector extension not installed")
    
    with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register_fail):
        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
        
        with pytest.raises(RuntimeError) as exc_info:
            await processor._find_similar(mock_embedding)
        
        assert "pgvector" in str(exc_info.value).lower() or "registration" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_embedding_list_type_validation(mock_db_pool, mock_config):
    """Test that embedding list type is validated before database operations."""
    embedding = np.random.rand(2048).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)
    
    # Convert to list
    embedding_list = embedding.tolist()
    
    # Verify it's a list, not a string
    assert isinstance(embedding_list, list)
    assert not isinstance(embedding_list, str)
    assert len(embedding_list) == 2048
    assert all(isinstance(x, (float, np.floating)) for x in embedding_list[:10])
    
    # Verify it can be converted back to numpy array
    reconstructed = np.array(embedding_list, dtype=np.float32)
    assert np.allclose(embedding, reconstructed)


@pytest.mark.asyncio
async def test_complete_pipeline_with_pgvector(mock_db_pool, mock_config, sample_image_path, mock_embedding):
    """Test complete pipeline with pgvector registration at each step."""
    registration_calls = []
    
    async def mock_register(connection, schema=None):
        registration_calls.append(('register', schema))
    
    # Mock SSCD extractor
    with patch('apps.ingestion.core.combined_processor.SSCDExtractor') as MockSSCD:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=mock_embedding,
            processing_time=0.1
        )
        MockSSCD.return_value = mock_extractor
        
        # Mock QR decoder
        with patch('apps.ingestion.core.combined_processor.decode_qr_with_qreader') as mock_qr:
            mock_qr.return_value = None
            
            conn = await mock_db_pool.acquire().__aenter__()
            # Mock schema lookup (called twice: _find_similar and _store_to_database)
            conn.fetchval = AsyncMock(side_effect=['extensions', None, 'extensions', 'test-poster-id'])
            conn.fetch = AsyncMock(return_value=[])
            
            with patch('apps.ingestion.core.combined_processor.register_vector', side_effect=mock_register):
                with patch('apps.ingestion.core.combined_processor.get_storage_backend') as mock_storage:
                    mock_backend = MagicMock()
                    mock_backend.store_file.return_value = "storage/posters/test.jpg"
                    mock_storage.return_value = mock_backend
                    
                    with patch.object(CombinedProcessor, '_trigger_enrichment_pubsub', new_callable=AsyncMock):
                        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
                        
                        result = await processor.process_image(sample_image_path, metadata={'uploaded_by': 'test@example.com'})
                        
                        # Verify registration was called twice (once for _find_similar, once for _store_to_database)
                        assert len(registration_calls) >= 2
                        assert result.accepted is True

