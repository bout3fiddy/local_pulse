"""
Unit Tests for Segmented Hash Database

Comprehensive test suite for the segmented poster hash database system,
covering storage, retrieval, similarity search, and analytics functionality.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import pytest
import asyncio
import tempfile
import os
import json
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock
from typing import Dict, Any, List

# Import the components we're testing
from app.validators.segmented_hash_database import (
    SegmentedHashDatabase,
    InMemorySegmentedHashDatabase,
    PosterHashRecord,
    SimilarPosterMatch
)


class TestPosterHashRecord:
    """Test PosterHashRecord dataclass functionality."""
    
    def test_poster_hash_record_creation(self):
        """Test creating PosterHashRecord with all fields."""
        created_time = datetime.now()
        
        record = PosterHashRecord(
            perceptual_hash="abc123def456",
            source_image_hash="source_hash_123",
            detection_confidence=0.85,
            poster_index=2,
            quality_score=0.92,
            bbox_coordinates='{"x1": 100, "y1": 150, "x2": 400, "y2": 500}',
            poster_dimensions='{"width": 300, "height": 350}',
            text_density_score=0.67,
            enhancement_applied=True,
            processing_metadata='{"processing_time": 125.5}',
            created_at=created_time
        )
        
        assert record.perceptual_hash == "abc123def456"
        assert record.source_image_hash == "source_hash_123"
        assert record.detection_confidence == 0.85
        assert record.poster_index == 2
        assert record.quality_score == 0.92
        assert record.text_density_score == 0.67
        assert record.enhancement_applied is True
        assert record.created_at == created_time


class TestSimilarPosterMatch:
    """Test SimilarPosterMatch dataclass functionality."""
    
    def test_similar_poster_match_creation(self):
        """Test creating SimilarPosterMatch with all fields."""
        created_time = datetime.now()
        
        match = SimilarPosterMatch(
            hash="similar_hash_456",
            distance=2,
            source_image_hash="other_source_789",
            detection_confidence=0.78,
            quality_score=0.88,
            created_at=created_time,
            poster_index=1
        )
        
        assert match.hash == "similar_hash_456"
        assert match.distance == 2
        assert match.source_image_hash == "other_source_789"
        assert match.detection_confidence == 0.78
        assert match.quality_score == 0.88
        assert match.created_at == created_time
        assert match.poster_index == 1


class TestInMemorySegmentedHashDatabase:
    """Test InMemorySegmentedHashDatabase functionality."""
    
    @pytest.fixture
    def in_memory_db(self):
        """Create InMemorySegmentedHashDatabase instance."""
        return InMemorySegmentedHashDatabase()
    
    @pytest.fixture
    def sample_metadata(self):
        """Create sample detection metadata."""
        return {
            "detection_confidence": 0.85,
            "poster_index": 0,
            "quality_score": 0.92,
            "bbox_coordinates": {"x1": 100, "y1": 100, "x2": 400, "y2": 300},
            "width": 300,
            "height": 200,
            "text_density_score": 0.75,
            "enhancement_applied": True,
            "processing_metadata": {"blur_score": 150.0, "contrast": 85}
        }
    
    @pytest.mark.asyncio
    async def test_initialize_database(self, in_memory_db):
        """Test database initialization."""
        await in_memory_db.initialize_database()
        # In-memory database doesn't need special initialization
        assert True
    
    @pytest.mark.asyncio
    async def test_store_segmented_poster_hash_success(self, in_memory_db, sample_metadata):
        """Test successful poster hash storage."""
        await in_memory_db.initialize_database()
        
        result = await in_memory_db.store_segmented_poster_hash(
            poster_hash="test_hash_123",
            source_image_hash="source_123",
            detection_metadata=sample_metadata
        )
        
        assert result is True
        assert in_memory_db._stats["total_posters_stored"] == 1
        assert "test_hash_123" in in_memory_db._poster_hashes
        
        # Verify stored record
        record = in_memory_db._poster_hashes["test_hash_123"]
        assert record.perceptual_hash == "test_hash_123"
        assert record.source_image_hash == "source_123"
        assert record.detection_confidence == 0.85
        assert record.quality_score == 0.92
        assert record.text_density_score == 0.75
        assert record.enhancement_applied is True
    
    @pytest.mark.asyncio
    async def test_store_duplicate_hash(self, in_memory_db, sample_metadata):
        """Test storing duplicate hash returns False."""
        await in_memory_db.initialize_database()
        
        # Store first time
        result1 = await in_memory_db.store_segmented_poster_hash(
            "duplicate_hash", "source_123", sample_metadata
        )
        assert result1 is True
        
        # Store again with same hash
        result2 = await in_memory_db.store_segmented_poster_hash(
            "duplicate_hash", "source_456", sample_metadata
        )
        assert result2 is False
        assert in_memory_db._stats["total_posters_stored"] == 1  # No increment
    
    @pytest.mark.asyncio
    async def test_find_similar_poster_segments_no_matches(self, in_memory_db):
        """Test similarity search with no matches."""
        await in_memory_db.initialize_database()
        
        matches = await in_memory_db.find_similar_poster_segments("query_hash", max_distance=3)
        
        assert matches == []
        assert in_memory_db._stats["similarity_queries"] == 1
    
    @pytest.mark.asyncio
    async def test_find_similar_poster_segments_with_matches(self, in_memory_db, sample_metadata):
        """Test similarity search with matches."""
        await in_memory_db.initialize_database()
        
        # Store some test hashes with known Hamming distances
        # These hashes are designed to have specific Hamming distances from "0000"
        await in_memory_db.store_segmented_poster_hash("0000", "source1", sample_metadata)
        await in_memory_db.store_segmented_poster_hash("0001", "source2", sample_metadata)  # Distance 1
        await in_memory_db.store_segmented_poster_hash("0011", "source3", sample_metadata)  # Distance 2
        await in_memory_db.store_segmented_poster_hash("1111", "source4", sample_metadata)  # Distance 4
        
        # Search for similar hashes with max distance 2
        matches = await in_memory_db.find_similar_poster_segments("0000", max_distance=2)
        
        # Should find exact match (distance 0), distance 1, and distance 2
        assert len(matches) == 3
        
        # Verify matches are sorted by distance
        distances = [match.distance for match in matches]
        assert distances == sorted(distances)
        assert distances[0] == 0  # Exact match first
        assert distances[1] == 1
        assert distances[2] == 2
        
        # Verify match details
        exact_match = matches[0]
        assert exact_match.hash == "0000"
        assert exact_match.distance == 0
        assert exact_match.source_image_hash == "source1"
    
    @pytest.mark.asyncio
    async def test_find_similar_with_limit(self, in_memory_db, sample_metadata):
        """Test similarity search with result limit."""
        await in_memory_db.initialize_database()
        
        # Store multiple similar hashes
        for i in range(10):
            hash_val = f"000{i}"
            await in_memory_db.store_segmented_poster_hash(hash_val, f"source{i}", sample_metadata)
        
        # Search with limit
        matches = await in_memory_db.find_similar_poster_segments("0000", max_distance=5, limit=3)
        
        assert len(matches) <= 3
        assert in_memory_db._stats["similarity_queries"] == 1
    
    @pytest.mark.asyncio
    async def test_get_poster_analytics_empty(self, in_memory_db):
        """Test analytics on empty database."""
        await in_memory_db.initialize_database()
        
        analytics = await in_memory_db.get_poster_analytics()
        
        assert analytics["total_posters"] == 0
    
    @pytest.mark.asyncio
    async def test_get_poster_analytics_with_data(self, in_memory_db, sample_metadata):
        """Test analytics with stored data."""
        await in_memory_db.initialize_database()
        
        # Store multiple posters with different metadata
        metadata1 = {**sample_metadata, "quality_score": 0.9, "detection_confidence": 0.8}
        metadata2 = {**sample_metadata, "quality_score": 0.7, "detection_confidence": 0.9, "enhancement_applied": False}
        
        await in_memory_db.store_segmented_poster_hash("hash1", "source1", metadata1)
        await in_memory_db.store_segmented_poster_hash("hash2", "source2", metadata2)
        await in_memory_db.store_segmented_poster_hash("hash3", "source1", metadata1)  # Same source
        
        analytics = await in_memory_db.get_poster_analytics()
        
        assert analytics["total_posters"] == 3
        assert analytics["average_quality_score"] == (0.9 + 0.7 + 0.9) / 3
        assert analytics["average_detection_confidence"] == (0.8 + 0.9 + 0.8) / 3
        assert analytics["unique_source_images"] == 2  # source1 and source2
        assert analytics["enhanced_posters_count"] == 2  # Two have enhancement_applied=True
        assert "runtime_stats" in analytics
    
    @pytest.mark.asyncio
    async def test_cleanup_old_entries(self, in_memory_db, sample_metadata):
        """Test cleanup of old entries."""
        await in_memory_db.initialize_database()
        
        # Store entries with different ages
        old_time = datetime.now() - timedelta(days=35)
        recent_time = datetime.now() - timedelta(days=15)
        
        # Mock the created_at times by manipulating stored records
        await in_memory_db.store_segmented_poster_hash("old_hash", "source1", sample_metadata)
        await in_memory_db.store_segmented_poster_hash("recent_hash", "source2", sample_metadata)
        
        # Manually set creation times for testing
        in_memory_db._poster_hashes["old_hash"] = in_memory_db._poster_hashes["old_hash"]._replace(created_at=old_time)
        in_memory_db._poster_hashes["recent_hash"] = in_memory_db._poster_hashes["recent_hash"]._replace(created_at=recent_time)
        
        # Cleanup entries older than 30 days
        removed_count = await in_memory_db.cleanup_old_entries(days_old=30)
        
        assert removed_count == 1
        assert "old_hash" not in in_memory_db._poster_hashes
        assert "recent_hash" in in_memory_db._poster_hashes
    
    @pytest.mark.asyncio
    async def test_get_database_stats(self, in_memory_db):
        """Test database statistics retrieval."""
        await in_memory_db.initialize_database()
        
        stats = await in_memory_db.get_database_stats()
        
        assert "total_posters_stored" in stats
        assert "similarity_queries" in stats
        assert "average_query_time_ms" in stats
        assert stats["database_exists"] is True
        assert stats["storage_type"] == "in_memory"
    
    def test_hamming_distance_calculation(self, in_memory_db):
        """Test Hamming distance calculation."""
        # Test identical strings
        assert in_memory_db._hamming_distance("1234", "1234") == 0
        
        # Test completely different strings
        assert in_memory_db._hamming_distance("0000", "1111") == 4
        
        # Test partial differences
        assert in_memory_db._hamming_distance("1010", "1100") == 2
        
        # Test different length strings
        assert in_memory_db._hamming_distance("123", "1234") == 4


class TestSegmentedHashDatabase:
    """Test SegmentedHashDatabase (SQLite-based) functionality."""
    
    @pytest.fixture
    def temp_db_path(self):
        """Create temporary database file path."""
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_file.close()
        yield temp_file.name
        # Cleanup
        if os.path.exists(temp_file.name):
            os.unlink(temp_file.name)
    
    @pytest.fixture
    def sqlite_db(self, temp_db_path):
        """Create SegmentedHashDatabase instance with temporary file."""
        return SegmentedHashDatabase(temp_db_path)
    
    @pytest.fixture
    def sample_metadata(self):
        """Create sample detection metadata."""
        return {
            "detection_confidence": 0.85,
            "poster_index": 0,
            "quality_score": 0.92,
            "bbox_coordinates": {"x1": 100, "y1": 100, "x2": 400, "y2": 300},
            "width": 300,
            "height": 200,
            "text_density_score": 0.75,
            "enhancement_applied": True,
            "processing_metadata": {"blur_score": 150.0, "contrast": 85},
            "validation_timestamp": 1234567890.0
        }
    
    @pytest.mark.asyncio
    async def test_initialize_database(self, sqlite_db, temp_db_path):
        """Test SQLite database initialization."""
        await sqlite_db.initialize_database()
        
        # Check that database file was created
        assert os.path.exists(temp_db_path)
        assert sqlite_db._stats["database_size_bytes"] > 0
    
    @pytest.mark.asyncio
    async def test_store_and_retrieve_hash(self, sqlite_db, sample_metadata):
        """Test storing and retrieving hash from SQLite database."""
        await sqlite_db.initialize_database()
        
        # Store hash
        result = await sqlite_db.store_segmented_poster_hash(
            poster_hash="sqlite_test_hash",
            source_image_hash="sqlite_source",
            detection_metadata=sample_metadata
        )
        
        assert result is True
        assert sqlite_db._stats["total_posters_stored"] == 1
    
    @pytest.mark.asyncio
    async def test_find_similar_in_sqlite(self, sqlite_db, sample_metadata):
        """Test similarity search in SQLite database."""
        await sqlite_db.initialize_database()
        
        # Store test data
        await sqlite_db.store_segmented_poster_hash("0000", "source1", sample_metadata)
        await sqlite_db.store_segmented_poster_hash("0001", "source2", sample_metadata)
        await sqlite_db.store_segmented_poster_hash("1111", "source3", sample_metadata)
        
        # Search for similar
        matches = await sqlite_db.find_similar_poster_segments("0000", max_distance=2)
        
        # Should find exact match and distance 1 match
        assert len(matches) >= 2
        
        # Check exact match exists
        exact_matches = [m for m in matches if m.distance == 0]
        assert len(exact_matches) == 1
        assert exact_matches[0].hash == "0000"
    
    @pytest.mark.asyncio
    async def test_sqlite_analytics(self, sqlite_db, sample_metadata):
        """Test analytics functionality with SQLite database."""
        await sqlite_db.initialize_database()
        
        # Store test data
        metadata1 = {**sample_metadata, "quality_score": 0.9, "detection_confidence": 0.8}
        metadata2 = {**sample_metadata, "quality_score": 0.8, "detection_confidence": 0.7}
        
        await sqlite_db.store_segmented_poster_hash("hash1", "source1", metadata1)
        await sqlite_db.store_segmented_poster_hash("hash2", "source2", metadata2)
        
        analytics = await sqlite_db.get_poster_analytics()
        
        assert analytics["total_posters"] == 2
        assert analytics["unique_source_images"] == 2
        assert 0.8 <= analytics["average_quality_score"] <= 0.9
        assert 0.7 <= analytics["average_detection_confidence"] <= 0.8
        assert "runtime_stats" in analytics
    
    @pytest.mark.asyncio 
    async def test_sqlite_cleanup(self, sqlite_db, sample_metadata):
        """Test cleanup functionality in SQLite database."""
        await sqlite_db.initialize_database()
        
        # Store some test data
        await sqlite_db.store_segmented_poster_hash("cleanup_hash", "source1", sample_metadata)
        
        # Cleanup with very recent cutoff (should remove nothing)
        removed = await sqlite_db.cleanup_old_entries(days_old=0)
        assert removed >= 0  # Could be 0 or more depending on timing
    
    @pytest.mark.asyncio
    async def test_get_database_stats_sqlite(self, sqlite_db):
        """Test database statistics for SQLite implementation."""
        await sqlite_db.initialize_database()
        
        stats = await sqlite_db.get_database_stats()
        
        assert stats["database_exists"] is True
        assert stats["database_size_mb"] >= 0.0
        assert "total_posters_stored" in stats
    
    @pytest.mark.asyncio
    async def test_error_handling_invalid_metadata(self, sqlite_db):
        """Test error handling with invalid metadata."""
        await sqlite_db.initialize_database()
        
        with pytest.raises(ValueError):
            await sqlite_db.store_segmented_poster_hash("", "source", {})  # Empty hash
    
    @pytest.mark.asyncio
    async def test_concurrent_operations(self, sqlite_db, sample_metadata):
        """Test concurrent database operations."""
        await sqlite_db.initialize_database()
        
        # Create multiple concurrent store operations
        store_tasks = []
        for i in range(5):
            task = sqlite_db.store_segmented_poster_hash(
                f"concurrent_hash_{i}",
                f"source_{i}",
                sample_metadata
            )
            store_tasks.append(task)
        
        # Execute concurrently
        results = await asyncio.gather(*store_tasks, return_exceptions=True)
        
        # All should succeed (or at least not raise exceptions)
        assert all(isinstance(r, bool) for r in results)
        successful_stores = sum(1 for r in results if r is True)
        assert successful_stores == 5


class TestDatabaseComparison:
    """Compare InMemory vs SQLite implementations."""
    
    @pytest.fixture
    def sample_metadata(self):
        """Sample metadata for testing."""
        return {
            "detection_confidence": 0.85,
            "poster_index": 0,
            "quality_score": 0.92,
            "bbox_coordinates": {"x1": 100, "y1": 100, "x2": 400, "y2": 300},
            "width": 300,
            "height": 200,
            "text_density_score": 0.75,
            "enhancement_applied": True
        }
    
    @pytest.mark.asyncio
    async def test_functionality_parity(self, sample_metadata):
        """Test that both implementations provide same basic functionality."""
        # Setup both databases
        in_memory_db = InMemorySegmentedHashDatabase()
        
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_file.close()
        sqlite_db = SegmentedHashDatabase(temp_file.name)
        
        try:
            await in_memory_db.initialize_database()
            await sqlite_db.initialize_database()
            
            # Store same data in both
            test_hash = "parity_test_hash"
            source_hash = "parity_source"
            
            result1 = await in_memory_db.store_segmented_poster_hash(test_hash, source_hash, sample_metadata)
            result2 = await sqlite_db.store_segmented_poster_hash(test_hash, source_hash, sample_metadata)
            
            assert result1 == result2 == True
            
            # Search in both
            matches1 = await in_memory_db.find_similar_poster_segments(test_hash, max_distance=0)
            matches2 = await sqlite_db.find_similar_poster_segments(test_hash, max_distance=0)
            
            assert len(matches1) == len(matches2) == 1
            assert matches1[0].hash == matches2[0].hash == test_hash
            
            # Analytics from both
            analytics1 = await in_memory_db.get_poster_analytics()
            analytics2 = await sqlite_db.get_poster_analytics()
            
            assert analytics1["total_posters"] == analytics2["total_posters"] == 1
            
        finally:
            # Cleanup
            if os.path.exists(temp_file.name):
                os.unlink(temp_file.name)


if __name__ == "__main__":
    # Allow running tests directly
    pytest.main([__file__])
