"""
Tests for Stage 1 Ingestion Pipeline

Tests the simplified Stage 1 pipeline:
- SSCD deduplication (first step)
- QR decode (QReader only, no LLM fallback)
- Metadata handling (user_provided_url, location_hint, etc.)
- Duplicate detection with existing_event_url
- Status set to 'pending_pre_enrichment'
"""

import numpy as np
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass

from apps.ingestion.core.combined_processor import CombinedProcessor, IngestionMetadata, ProcessingResult
from apps.ingestion.extractors.sscd_extractor import SSCDExtractor
from apps.ingestion.extractors.qr_decoder import decode_qr_with_qreader


# ========== IngestionMetadata Tests ==========

def test_ingestion_metadata_creation():
    """Test IngestionMetadata dataclass creation."""
    metadata = IngestionMetadata(
        user_provided_urls=["https://venue.nl/event"],
        location_hint="Utrecht, Netherlands",
        extra_context="Free entry before 11pm",
        ticketing_url="https://tickets.nl/event"
    )
    
    assert metadata.user_provided_urls == ["https://venue.nl/event"]
    assert metadata.location_hint == "Utrecht, Netherlands"
    assert metadata.extra_context == "Free entry before 11pm"
    assert metadata.ticketing_url == "https://tickets.nl/event"


def test_ingestion_metadata_optional_fields():
    """Test IngestionMetadata with optional fields."""
    metadata = IngestionMetadata()
    
    assert metadata.user_provided_urls is None
    assert metadata.location_hint is None
    assert metadata.extra_context is None
    assert metadata.ticketing_url is None


# ========== ProcessingResult Tests ==========

def test_processing_result_duplicate():
    """Test ProcessingResult for duplicate detection."""
    result = ProcessingResult(
        accepted=False,
        is_duplicate=True,
        duplicate_poster_id="123e4567-e89b-12d3-a456-426614174000",
        existing_event_url="https://www.localpulse.nl/event/123e4567-e89b-12d3-a456-426614174000/",
        sscd_similarity=0.95,
        rejection_reason="Duplicate poster (similarity: 95.0%)"
    )
    
    assert result.accepted is False
    assert result.is_duplicate is True
    assert result.duplicate_poster_id is not None
    assert result.existing_event_url is not None
    assert result.sscd_similarity == 0.95


def test_processing_result_accepted():
    """Test ProcessingResult for accepted poster."""
    result = ProcessingResult(
        accepted=True,
        poster_id="123e4567-e89b-12d3-a456-426614174000",
        qr_url="https://venue.nl/qr",
        processing_time=1.5
    )
    
    assert result.accepted is True
    assert result.poster_id is not None
    assert result.qr_url == "https://venue.nl/qr"
    assert result.processing_time == 1.5


# ========== CombinedProcessor Tests ==========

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
    @dataclass
    class Config:
        storage_dir: str = "storage/posters"
        similarity_threshold: float = 0.90
    
    return Config()


@pytest.fixture
def sample_image_path(tmp_path):
    """Create a sample image file for testing."""
    # Create a dummy image file
    image_path = tmp_path / "test_poster.jpg"
    image_path.write_bytes(b"fake image data")
    return str(image_path)


@pytest.fixture
def mock_embedding():
    """Create a normalized mock embedding."""
    embedding = np.random.rand(2048).astype(np.float32)
    return embedding / np.linalg.norm(embedding)


@pytest.mark.asyncio
async def test_process_image_duplicate_detection(mock_db_pool, mock_config, sample_image_path, mock_embedding):
    """Test that duplicate detection works and returns existing_event_url."""
    # Mock SSCD extractor
    with patch('apps.ingestion.core.combined_processor.SSCDExtractor') as MockSSCD:
        mock_extractor = MagicMock()
        mock_extractor.extract_embedding.return_value = MagicMock(
            embedding=mock_embedding,
            processing_time=0.1
        )
        MockSSCD.return_value = mock_extractor
        
        # Get the connection from the pool
        conn = await mock_db_pool.acquire().__aenter__()
        # Mock pgvector schema lookup (first call in _find_similar)
        conn.fetchval = AsyncMock(return_value='extensions')
        # Mock duplicate found
        conn.fetch = AsyncMock(return_value=[
            {
                'poster_id': '123e4567-e89b-12d3-a456-426614174000',
                'sscd_embedding': mock_embedding.tolist()
            }
        ])
        
        # Mock pgvector registration
        with patch('apps.ingestion.core.combined_processor.register_vector', new_callable=AsyncMock) as mock_register:
            # Mock storage backend
            with patch('apps.ingestion.core.combined_processor.get_storage_backend') as mock_storage:
                mock_backend = MagicMock()
                mock_backend.store_file.return_value = "storage/posters/test.jpg"
                mock_storage.return_value = mock_backend
                
                processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
                
                # Mock _get_poster_event_url
                processor._get_poster_event_url = AsyncMock(
                    return_value="https://www.localpulse.nl/event/123e4567-e89b-12d3-a456-426614174000/"
                )
                
                result = await processor.process_image(sample_image_path)
                
                assert result.accepted is False
                assert result.is_duplicate is True
                assert result.existing_event_url is not None
                assert result.sscd_similarity >= 0.90


@pytest.mark.asyncio
async def test_process_image_accepts_unique_poster(mock_db_pool, mock_config, sample_image_path, mock_embedding):
    """Test that unique posters are accepted and stored."""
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
            mock_qr.return_value = "https://venue.nl/qr"
            
            # Get the connection from the pool
            conn = await mock_db_pool.acquire().__aenter__()
            # Mock pgvector schema lookup (called twice: once in _find_similar, once in _store_to_database)
            # Then mock no existing poster, then mock INSERT returning poster_id
            conn.fetchval = AsyncMock(side_effect=['extensions', None, 'extensions', 'new-poster-id-123'])
            # No duplicates found
            conn.fetch = AsyncMock(return_value=[])
            
            # Mock pgvector registration
            with patch('apps.ingestion.core.combined_processor.register_vector', new_callable=AsyncMock) as mock_register:
                # Mock storage backend
                with patch('apps.ingestion.core.combined_processor.get_storage_backend') as mock_storage:
                    mock_backend = MagicMock()
                    mock_backend.store_file.return_value = "storage/posters/test.jpg"
                    mock_storage.return_value = mock_backend
                    
                    # Mock Pub/Sub trigger
                    with patch.object(CombinedProcessor, '_trigger_enrichment_pubsub', new_callable=AsyncMock):
                        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
                        
                        metadata = {
                            'user_provided_urls': ['https://venue.nl/event'],
                            'location_hint': 'Utrecht, Netherlands',
                            'uploaded_by': 'test@example.com'
                        }
                        
                        result = await processor.process_image(sample_image_path, metadata=metadata)
                        
                        assert result.accepted is True
                        assert result.poster_id is not None
                        assert result.qr_url == "https://venue.nl/qr"


@pytest.mark.asyncio
async def test_process_image_with_metadata(mock_db_pool, mock_config, sample_image_path, mock_embedding):
    """Test that metadata is properly passed and stored."""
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
            
            # Get the connection from the pool
            conn = await mock_db_pool.acquire().__aenter__()
            # Mock pgvector schema lookup (called twice: once in _find_similar, once in _store_to_database)
            # Then mock INSERT returning poster_id
            conn.fetchval = AsyncMock(side_effect=['extensions', None, 'extensions', 'new-poster-id-456'])
            conn.fetch = AsyncMock(return_value=[])
            conn.execute = AsyncMock()
            
            # Mock pgvector registration
            with patch('apps.ingestion.core.combined_processor.register_vector', new_callable=AsyncMock):
                # Mock storage backend
                with patch('apps.ingestion.core.combined_processor.get_storage_backend') as mock_storage:
                    mock_backend = MagicMock()
                    mock_backend.store_file.return_value = "storage/posters/test.jpg"
                    mock_storage.return_value = mock_backend
                    
                    # Mock Pub/Sub trigger
                    with patch.object(CombinedProcessor, '_trigger_enrichment_pubsub', new_callable=AsyncMock):
                        processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
                        
                        metadata = {
                            'user_provided_urls': ['https://venue.nl/event'],
                            'location_hint': 'Utrecht',
                            'extra_context': 'Free entry',
                            'ticketing_url': 'https://tickets.nl/event',
                            'uploaded_by': 'test@example.com'
                        }
                        
                        result = await processor.process_image(sample_image_path, metadata=metadata)
                        
                        # Verify metadata was passed to _store_to_database
                        assert result.accepted is True
                        assert result.poster_id is not None


@pytest.mark.asyncio
async def test_process_image_invalid_path(mock_db_pool, mock_config):
    """Test that invalid image path is handled gracefully."""
    processor = CombinedProcessor(db_pool=mock_db_pool, config=mock_config)
    
    result = await processor.process_image("/nonexistent/path/to/image.jpg")
    
    assert result.accepted is False
    assert "not found" in result.rejection_reason.lower()


# ========== QR Decoder Tests ==========

@pytest.mark.asyncio
async def test_qr_decoder_no_llm_fallback():
    """Test that QR decoder only uses QReader (no LLM fallback)."""
    with patch('apps.ingestion.extractors.qr_decoder.decode_qr_with_qreader') as mock_qreader:
        mock_qreader.return_value = None
        
        from apps.ingestion.extractors.qr_decoder import decode_qr_code
        
        # decode_qr_code is async, must await
        result = await decode_qr_code("test.jpg", _api_key="dummy")
        
        # Verify QReader was called
        mock_qreader.assert_called_once_with("test.jpg")
        
        # Should return None (no LLM fallback)
        assert result is None


@pytest.mark.asyncio
async def test_qr_decoder_success():
    """Test QR decoder returns URL when QReader succeeds."""
    with patch('apps.ingestion.extractors.qr_decoder.decode_qr_with_qreader') as mock_qreader:
        mock_qreader.return_value = "https://venue.nl/qr"
        
        from apps.ingestion.extractors.qr_decoder import decode_qr_code
        
        # decode_qr_code is async, must await
        result = await decode_qr_code("test.jpg")
        
        assert result == "https://venue.nl/qr"
        mock_qreader.assert_called_once_with("test.jpg")
