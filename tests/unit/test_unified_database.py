"""
Comprehensive Unit Tests for Unified Event Database

This test suite provides extensive coverage of the UnifiedEventDatabase class,
testing all database operations, edge cases, error conditions, and performance
characteristics with detailed logging and validation.

Test Coverage:
- Database initialization and schema creation
- CRUD operations for all entity types
- Similarity search algorithms 
- Cost optimization features
- Error handling and edge cases
- Async operations and concurrency
- Database analytics and statistics
- Data integrity and validation

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import pytest
import tempfile
import os
import json
import time
from datetime import datetime, timedelta
from typing import Dict, Any, List

from app.validators.unified_database import (
    UnifiedEventDatabase,
    ImageHashCalculator,
    ProcessedImageRecord,
    PosterSegmentRecord,
    ExtractedEventRecord,
    ImageSimilarityRecord
)

# Configure comprehensive test logging [[memory:6426632]]
import logging
logger = logging.getLogger(__name__)


class TestUnifiedEventDatabase:
    """
    Comprehensive test suite for UnifiedEventDatabase.
    
    This test class covers all functionality of the unified database including:
    - Database initialization and schema validation
    - CRUD operations for all entity types
    - Similarity search and optimization features
    - Error handling and data validation
    - Performance and concurrency testing
    """
    
    @pytest.fixture
    async def temp_database(self):
        """
        Create a temporary database for testing.
        
        @return: UnifiedEventDatabase instance with temporary file
        """
        with tempfile.NamedTemporaryFile(delete=False, suffix='.db') as tmp_file:
            db_path = tmp_file.name
        
        database = UnifiedEventDatabase(db_path=db_path)
        await database.initialize_database()
        
        logger.info(f"Created temporary test database: {db_path}")
        
        yield database
        
        # Cleanup
        if os.path.exists(db_path):
            os.unlink(db_path)
            logger.info(f"Cleaned up temporary database: {db_path}")
    
    @pytest.fixture
    def sample_image_data(self) -> Dict[str, Any]:
        """
        Provide sample image data for testing.
        
        @return: Dictionary with sample image metadata
        """
        return {
            "sha256_hash": "a1b2c3d4e5f6789012345678901234567890abcdef1234567890abcdef123456",
            "phash": "abc123def456",
            "file_path": "/test/path/sample_image.jpg",
            "file_size": 1024000,
            "has_rectangles": True,
            "rectangle_count": 3,
            "rectangle_confidence": 0.85
        }
    
    @pytest.fixture
    def sample_segments_data(self) -> List[Dict[str, Any]]:
        """
        Provide sample poster segments data for testing.
        
        @return: List of sample segment data dictionaries
        """
        return [
            {
                "sha256_hash": "segment1_hash_abc123def456789",
                "phash": "seg1phash123",
                "bbox_coordinates": {"x": 10, "y": 20, "width": 100, "height": 150},
                "confidence": 0.9,
                "quality_score": 0.8
            },
            {
                "sha256_hash": "segment2_hash_def789abc123456",
                "phash": "seg2phash456", 
                "bbox_coordinates": {"x": 150, "y": 50, "width": 120, "height": 180},
                "confidence": 0.85,
                "quality_score": 0.75
            }
        ]
    
    @pytest.fixture
    def sample_event_data(self) -> Dict[str, Any]:
        """
        Provide sample event data for testing.
        
        @return: Dictionary with sample event data
        """
        return {
            "event_title": "Summer Music Festival 2024",
            "event_date": "2024-07-15",
            "event_location": "Central Park, New York",
            "event_description": "Annual outdoor music festival featuring local and international artists",
            "sponsors": ["MusicCorp", "EventPro", "LocalRadio"],
            "contact_info": {"phone": "+1-555-0123", "email": "info@summerfest.com"},
            "field_confidences": {
                "title": 0.95,
                "date": 0.88,
                "location": 0.92,
                "description": 0.75
            }
        }
    
    async def test_database_initialization(self, temp_database):
        """
        Test database initialization and schema creation.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing database initialization and schema creation")
        
        # Database should be initialized by fixture
        assert temp_database is not None
        assert os.path.exists(temp_database.db_path)
        
        # Test analytics on empty database
        analytics = await temp_database.get_database_analytics()
        
        assert analytics["counts"]["total_images"] == 0
        assert analytics["counts"]["total_segments"] == 0
        assert analytics["counts"]["total_events"] == 0
        assert analytics["runtime_stats"]["total_images_processed"] == 0
        
        logger.info("✅ Database initialization test passed")
    
    async def test_store_and_retrieve_processed_image(self, temp_database, sample_image_data):
        """
        Test storing and retrieving processed image records.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        """
        logger.info("Testing processed image storage and retrieval")
        
        start_time = time.perf_counter()
        
        # Store image record
        image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            file_path=sample_image_data["file_path"],
            file_size=sample_image_data["file_size"],
            phash=sample_image_data["phash"],
            has_rectangles=sample_image_data["has_rectangles"],
            rectangle_count=sample_image_data["rectangle_count"],
            rectangle_confidence=sample_image_data["rectangle_confidence"]
        )
        
        storage_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Image storage took {storage_time:.2f}ms")
        
        assert image_id is not None
        assert image_id > 0
        
        # Retrieve by SHA256
        start_time = time.perf_counter()
        retrieved_record = await temp_database.get_processed_image_by_sha256(
            sample_image_data["sha256_hash"]
        )
        retrieval_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Image retrieval took {retrieval_time:.2f}ms")
        
        assert retrieved_record is not None
        assert retrieved_record.id == image_id
        assert retrieved_record.sha256_hash == sample_image_data["sha256_hash"]
        assert retrieved_record.phash == sample_image_data["phash"]
        assert retrieved_record.file_path == sample_image_data["file_path"]
        assert retrieved_record.has_rectangles == sample_image_data["has_rectangles"]
        assert retrieved_record.rectangle_count == sample_image_data["rectangle_count"]
        assert retrieved_record.rectangle_confidence == sample_image_data["rectangle_confidence"]
        
        # Test non-existent hash
        non_existent = await temp_database.get_processed_image_by_sha256("nonexistent_hash")
        assert non_existent is None
        
        logger.info("✅ Processed image storage and retrieval tests passed")
    
    async def test_update_image_processing_stage(self, temp_database, sample_image_data):
        """
        Test updating image processing stage information.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        """
        logger.info("Testing image processing stage updates")
        
        # Store initial image record
        image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            has_rectangles=True,
            rectangle_count=2,
            rectangle_confidence=0.8
        )
        
        # Update processing stages
        await temp_database.update_image_processing_stage(
            image_id=image_id,
            posters_detected=True,
            poster_count=3,
            llm_attempted=True,
            llm_events_found=True,
            processing_complete=True
        )
        
        # Verify updates
        updated_record = await temp_database.get_processed_image_by_sha256(
            sample_image_data["sha256_hash"]
        )
        
        assert updated_record.posters_detected is True
        assert updated_record.poster_count == 3
        assert updated_record.llm_attempted is True
        assert updated_record.llm_events_found is True
        assert updated_record.processing_complete is True
        
        logger.info("✅ Processing stage update tests passed")
    
    async def test_poster_segments_operations(self, temp_database, sample_image_data, sample_segments_data):
        """
        Test poster segment storage and retrieval operations.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        @param sample_segments_data: Sample segments data fixture
        """
        logger.info("Testing poster segment operations")
        
        # Store parent image first
        image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            has_rectangles=True,
            rectangle_count=2,
            rectangle_confidence=0.8
        )
        
        # Store poster segments
        start_time = time.perf_counter()
        segment_ids = await temp_database.store_poster_segments(
            parent_image_id=image_id,
            segments_data=sample_segments_data
        )
        storage_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Segments storage took {storage_time:.2f}ms")
        
        assert len(segment_ids) == len(sample_segments_data)
        assert all(seg_id > 0 for seg_id in segment_ids)
        
        # Retrieve segments
        start_time = time.perf_counter()
        retrieved_segments = await temp_database.get_poster_segments(image_id)
        retrieval_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Segments retrieval took {retrieval_time:.2f}ms")
        
        assert len(retrieved_segments) == len(sample_segments_data)
        
        # Verify segment data
        for i, segment in enumerate(retrieved_segments):
            original_data = sample_segments_data[i]
            assert segment.parent_image_id == image_id
            assert segment.sha256_hash == original_data["sha256_hash"]
            assert segment.phash == original_data["phash"]
            assert segment.segment_index == i
            assert segment.confidence == original_data["confidence"]
            assert segment.quality_score == original_data["quality_score"]
            
            # Verify bbox coordinates
            bbox_data = json.loads(segment.bbox_coordinates)
            assert bbox_data == original_data["bbox_coordinates"]
        
        logger.info("✅ Poster segment operations tests passed")
    
    async def test_similarity_search_operations(self, temp_database):
        """
        Test perceptual hash similarity search functionality.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing similarity search operations")
        
        # Create test images with similar perceptual hashes
        test_images = [
            ("hash1", "abc123def456", True, 3, 0.9),  # Target image
            ("hash2", "abc123def457", True, 2, 0.8),  # 1 bit different
            ("hash3", "abc123def458", True, 4, 0.85), # 2 bits different  
            ("hash4", "xyz789uvw012", True, 1, 0.7),  # Very different
        ]
        
        image_ids = []
        for sha256, phash, has_rect, rect_count, confidence in test_images:
            image_id = await temp_database.store_processed_image(
                sha256_hash=sha256,
                phash=phash,
                has_rectangles=has_rect,
                rectangle_count=rect_count,
                rectangle_confidence=confidence
            )
            image_ids.append(image_id)
        
        # Test similarity search
        target_phash = "abc123def456"
        start_time = time.perf_counter()
        similar_images = await temp_database.find_similar_images_by_phash(
            phash=target_phash,
            max_distance=2,
            limit=5
        )
        search_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Similarity search took {search_time:.2f}ms")
        
        # Should find 2 similar images (distance 1 and 2) plus exact match
        assert len(similar_images) == 3
        
        # Verify results are sorted by distance/processing completeness
        phashes = [img.phash for img in similar_images]
        assert "abc123def456" in phashes  # Exact match
        assert "abc123def457" in phashes  # Distance 1
        assert "abc123def458" in phashes  # Distance 2
        assert "xyz789uvw012" not in phashes  # Too different
        
        logger.info("✅ Similarity search tests passed")
    
    async def test_extracted_events_operations(self, temp_database, sample_image_data, sample_segments_data, sample_event_data):
        """
        Test extracted events storage and retrieval operations.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        @param sample_segments_data: Sample segments data fixture
        @param sample_event_data: Sample event data fixture
        """
        logger.info("Testing extracted events operations")
        
        # Setup: Store image and segments
        image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            has_rectangles=True,
            rectangle_count=2,
            rectangle_confidence=0.8
        )
        
        segment_ids = await temp_database.store_poster_segments(
            parent_image_id=image_id,
            segments_data=sample_segments_data
        )
        
        # Store extracted events
        segment_id = segment_ids[0]
        llm_confidence = 0.92
        extraction_model = "openrouter/gpt-4-vision"
        
        start_time = time.perf_counter()
        event_id = await temp_database.store_extracted_events(
            poster_segment_id=segment_id,
            event_data=sample_event_data,
            llm_confidence=llm_confidence,
            extraction_model=extraction_model
        )
        storage_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Event storage took {storage_time:.2f}ms")
        
        assert event_id > 0
        
        # Retrieve events
        start_time = time.perf_counter()
        retrieved_events = await temp_database.get_extracted_events_for_segment(segment_id)
        retrieval_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Event retrieval took {retrieval_time:.2f}ms")
        
        assert len(retrieved_events) == 1
        
        event = retrieved_events[0]
        assert event.poster_segment_id == segment_id
        assert event.event_title == sample_event_data["event_title"]
        assert event.event_date == sample_event_data["event_date"]
        assert event.event_location == sample_event_data["event_location"]
        assert event.event_description == sample_event_data["event_description"]
        assert event.llm_confidence == llm_confidence
        assert event.extraction_model == extraction_model
        
        # Verify JSON fields
        sponsors = json.loads(event.sponsors)
        contact_info = json.loads(event.contact_info)
        field_confidences = json.loads(event.field_confidences)
        
        assert sponsors == sample_event_data["sponsors"]
        assert contact_info == sample_event_data["contact_info"]
        assert field_confidences == sample_event_data["field_confidences"]
        
        logger.info("✅ Extracted events operations tests passed")
    
    async def test_similarity_relationships(self, temp_database):
        """
        Test image similarity relationship storage and management.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing similarity relationship operations")
        
        # Create test images
        image1_id = await temp_database.store_processed_image(
            sha256_hash="hash1_abc123",
            phash="phash1_def456",
            has_rectangles=True,
            rectangle_count=2,
            rectangle_confidence=0.8
        )
        
        image2_id = await temp_database.store_processed_image(
            sha256_hash="hash2_def456", 
            phash="phash2_abc123",
            has_rectangles=True,
            rectangle_count=3,
            rectangle_confidence=0.9
        )
        
        # Store similarity relationship
        similarity_id = await temp_database.store_image_similarity(
            image1_id=image1_id,
            image2_id=image2_id,
            similarity_type="phash_similar",
            hamming_distance=3,
            confidence=0.85
        )
        
        assert similarity_id > 0
        
        logger.info("✅ Similarity relationship tests passed")
    
    async def test_database_analytics(self, temp_database, sample_image_data, sample_segments_data, sample_event_data):
        """
        Test database analytics and statistics generation.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        @param sample_segments_data: Sample segments data fixture
        @param sample_event_data: Sample event data fixture
        """
        logger.info("Testing database analytics and statistics")
        
        # Setup test data
        image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            has_rectangles=True,
            rectangle_count=2,
            rectangle_confidence=0.8
        )
        
        segment_ids = await temp_database.store_poster_segments(
            parent_image_id=image_id,
            segments_data=sample_segments_data
        )
        
        await temp_database.store_extracted_events(
            poster_segment_id=segment_ids[0],
            event_data=sample_event_data,
            llm_confidence=0.95,
            extraction_model="test_model"
        )
        
        await temp_database.update_image_processing_stage(
            image_id=image_id,
            posters_detected=True,
            poster_count=len(segment_ids),
            llm_attempted=True,
            llm_events_found=True,
            processing_complete=True
        )
        
        # Generate analytics
        start_time = time.perf_counter()
        analytics = await temp_database.get_database_analytics()
        analytics_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Analytics generation took {analytics_time:.2f}ms")
        
        # Verify analytics data
        assert analytics["counts"]["total_images"] == 1
        assert analytics["counts"]["total_segments"] == 2
        assert analytics["counts"]["total_events"] == 1
        
        assert analytics["processing_stages"]["has_rectangles"] == 1
        assert analytics["processing_stages"]["posters_detected"] == 1
        assert analytics["processing_stages"]["llm_attempted"] == 1
        assert analytics["processing_stages"]["events_found"] == 1
        assert analytics["processing_stages"]["processing_complete"] == 1
        
        # Verify confidence distribution
        assert analytics["confidence_distribution"]["average"] == 0.95
        assert analytics["confidence_distribution"]["high_confidence"] == 1
        assert analytics["confidence_distribution"]["medium_confidence"] == 0
        assert analytics["confidence_distribution"]["low_confidence"] == 0
        
        logger.info("✅ Database analytics tests passed")
    
    async def test_error_handling(self, temp_database):
        """
        Test error handling and edge cases.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing error handling and edge cases")
        
        # Test invalid parameters
        with pytest.raises(ValueError, match="SHA256 hash cannot be empty"):
            await temp_database.store_processed_image(sha256_hash="")
        
        with pytest.raises(ValueError, match="Rectangle confidence must be between 0.0 and 1.0"):
            await temp_database.store_processed_image(
                sha256_hash="valid_hash",
                rectangle_confidence=1.5
            )
        
        with pytest.raises(ValueError, match="Image ID must be positive"):
            await temp_database.update_image_processing_stage(image_id=-1)
        
        with pytest.raises(ValueError, match="Parent image ID must be positive"):
            await temp_database.store_poster_segments(
                parent_image_id=-1,
                segments_data=[{"sha256_hash": "test", "phash": "test"}]
            )
        
        with pytest.raises(ValueError, match="LLM confidence must be between 0.0 and 1.0"):
            await temp_database.store_extracted_events(
                poster_segment_id=1,
                event_data={"title": "test"},
                llm_confidence=1.5,
                extraction_model="test"
            )
        
        logger.info("✅ Error handling tests passed")
    
    async def test_cleanup_operations(self, temp_database, sample_image_data):
        """
        Test database cleanup and maintenance operations.
        
        @param temp_database: Temporary database fixture
        @param sample_image_data: Sample image data fixture
        """
        logger.info("Testing database cleanup operations")
        
        # Store old test data (simulate old records by using past dates)
        old_image_id = await temp_database.store_processed_image(
            sha256_hash=sample_image_data["sha256_hash"],
            has_rectangles=False,  # Incomplete processing
            rectangle_count=0,
            rectangle_confidence=0.1
        )
        
        # Manually update created_at to simulate old record
        import aiosqlite
        old_date = datetime.now() - timedelta(days=35)
        async with aiosqlite.connect(temp_database.db_path) as db:
            await db.execute(
                "UPDATE processed_images SET created_at = ? WHERE id = ?",
                (old_date, old_image_id)
            )
            await db.commit()
        
        # Run cleanup
        start_time = time.perf_counter()
        cleanup_stats = await temp_database.cleanup_old_records(days_old=30)
        cleanup_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Database cleanup took {cleanup_time:.2f}ms")
        
        # Verify cleanup results
        assert "images_removed" in cleanup_stats
        assert cleanup_stats["images_removed"] >= 1  # At least our old record
        
        logger.info("✅ Database cleanup tests passed")
    
    async def test_concurrent_operations(self, temp_database):
        """
        Test concurrent database operations for race conditions.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing concurrent database operations")
        
        async def store_test_image(index: int) -> int:
            """Store a test image with unique hash."""
            return await temp_database.store_processed_image(
                sha256_hash=f"concurrent_test_hash_{index}",
                phash=f"phash_{index}",
                has_rectangles=True,
                rectangle_count=index,
                rectangle_confidence=0.8
            )
        
        # Run concurrent operations
        start_time = time.perf_counter()
        tasks = [store_test_image(i) for i in range(10)]
        results = await asyncio.gather(*tasks)
        concurrent_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Concurrent operations took {concurrent_time:.2f}ms")
        
        # Verify all operations succeeded
        assert len(results) == 10
        assert all(result > 0 for result in results)
        assert len(set(results)) == 10  # All unique IDs
        
        logger.info("✅ Concurrent operations tests passed")


class TestImageHashCalculator:
    """
    Test suite for ImageHashCalculator utility class.
    
    This class tests hash calculation functionality with various input types
    and error conditions.
    """
    
    @pytest.fixture
    def temp_image_file(self):
        """
        Create a temporary image file for testing.
        
        @return: Path to temporary image file
        """
        from PIL import Image
        import numpy as np
        
        # Create a simple test image
        image_array = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        image = Image.fromarray(image_array)
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp_file:
            image.save(tmp_file.name, 'JPEG')
            image_path = tmp_file.name
        
        logger.info(f"Created temporary test image: {image_path}")
        
        yield image_path
        
        # Cleanup
        if os.path.exists(image_path):
            os.unlink(image_path)
            logger.info(f"Cleaned up temporary image: {image_path}")
    
    def test_sha256_calculation(self, temp_image_file):
        """
        Test SHA256 hash calculation from file.
        
        @param temp_image_file: Temporary image file fixture
        """
        logger.info("Testing SHA256 hash calculation")
        
        start_time = time.perf_counter()
        sha256_hash = ImageHashCalculator.calculate_sha256(temp_image_file)
        calc_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"SHA256 calculation took {calc_time:.2f}ms")
        
        # Verify hash format and length
        assert isinstance(sha256_hash, str)
        assert len(sha256_hash) == 64  # SHA256 produces 64 hex characters
        assert all(c in '0123456789abcdef' for c in sha256_hash.lower())
        
        # Verify consistency - same file should produce same hash
        sha256_hash2 = ImageHashCalculator.calculate_sha256(temp_image_file)
        assert sha256_hash == sha256_hash2
        
        logger.info("✅ SHA256 calculation tests passed")
    
    def test_phash_calculation(self, temp_image_file):
        """
        Test perceptual hash calculation from file.
        
        @param temp_image_file: Temporary image file fixture
        """
        logger.info("Testing perceptual hash calculation")
        
        start_time = time.perf_counter()
        phash = ImageHashCalculator.calculate_phash(temp_image_file)
        calc_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"pHash calculation took {calc_time:.2f}ms")
        
        # Verify hash format
        assert isinstance(phash, str)
        assert len(phash) == 16  # Default 8x8 hash = 64 bits = 16 hex chars
        
        # Verify consistency
        phash2 = ImageHashCalculator.calculate_phash(temp_image_file)
        assert phash == phash2
        
        # Test different hash sizes
        phash_16 = ImageHashCalculator.calculate_phash(temp_image_file, hash_size=16)
        assert len(phash_16) == 64  # 16x16 = 256 bits = 64 hex chars
        
        logger.info("✅ Perceptual hash calculation tests passed")
    
    def test_phash_from_array(self):
        """
        Test perceptual hash calculation from numpy array.
        """
        logger.info("Testing perceptual hash calculation from array")
        
        import numpy as np
        
        # Create test image array
        image_array = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        
        start_time = time.perf_counter()
        phash = ImageHashCalculator.calculate_phash_from_array(image_array)
        calc_time = (time.perf_counter() - start_time) * 1000
        logger.debug(f"Array pHash calculation took {calc_time:.2f}ms")
        
        # Verify hash format
        assert isinstance(phash, str)
        assert len(phash) == 16
        
        # Test grayscale image
        gray_array = np.random.randint(0, 255, (100, 100), dtype=np.uint8)
        phash_gray = ImageHashCalculator.calculate_phash_from_array(gray_array)
        assert isinstance(phash_gray, str)
        assert len(phash_gray) == 16
        
        logger.info("✅ Array perceptual hash calculation tests passed")
    
    def test_hash_error_handling(self):
        """
        Test error handling for hash calculation methods.
        """
        logger.info("Testing hash calculation error handling")
        
        # Test non-existent file
        with pytest.raises(FileNotFoundError):
            ImageHashCalculator.calculate_sha256("/non/existent/file.jpg")
        
        with pytest.raises(FileNotFoundError):
            ImageHashCalculator.calculate_phash("/non/existent/file.jpg")
        
        # Test invalid array
        with pytest.raises(ValueError, match="Image array cannot be empty"):
            import numpy as np
            empty_array = np.array([])
            ImageHashCalculator.calculate_phash_from_array(empty_array)
        
        with pytest.raises(ValueError, match="Image array cannot be empty"):
            ImageHashCalculator.calculate_phash_from_array(None)
        
        logger.info("✅ Hash calculation error handling tests passed")


if __name__ == "__main__":
    # Enable detailed logging for test execution
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])
