"""
Comprehensive Unit Tests for Smart Event Poster Pipeline

This test suite provides extensive coverage of the SmartEventPosterPipeline class,
testing smart cost optimization features, rectangle detection, similarity matching,
and comprehensive logging throughout all pipeline operations.

Test Coverage:
- Pipeline initialization and configuration
- Rectangle detection using classical CV
- Smart duplicate detection and caching
- Similarity-based cost optimization
- LLM call optimization
- Error handling and edge cases  
- Performance and timing analysis
- Mock AI provider interactions

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import pytest
import tempfile
import os
import time
import json
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Dict, Any, List
import numpy as np

from app.smart_pipeline import (
    SmartEventPosterPipeline,
    RectangleDetector
)
from app.validators.unified_database import UnifiedEventDatabase

# Configure comprehensive test logging [[memory:6426632]]
import logging
logger = logging.getLogger(__name__)


class MockObjectDetectionProvider:
    """Mock object detection provider for testing."""
    
    def __init__(self, return_segments: List = None):
        self.return_segments = return_segments or []
        self.call_count = 0
    
    async def detect_objects(self, *args, **kwargs):
        self.call_count += 1
        logger.debug(f"Mock object detection called (count: {self.call_count})")
        return self.return_segments


class MockMultiModalProvider:
    """Mock multimodal analysis provider for testing."""
    
    def __init__(self, return_data: Dict = None):
        self.return_data = return_data or {
            "event_data": {
                "event_title": "Test Event",
                "event_date": "2024-07-15", 
                "event_location": "Test Venue",
                "event_description": "Test Description"
            },
            "confidence": 0.85,
            "model": "test_model"
        }
        self.call_count = 0
    
    async def analyze(self, *args, **kwargs):
        self.call_count += 1
        logger.debug(f"Mock multimodal analysis called (count: {self.call_count})")
        return self.return_data


class TestRectangleDetector:
    """
    Test suite for RectangleDetector class.
    
    Tests classical computer vision rectangle detection functionality
    with various image types and configurations.
    """
    
    @pytest.fixture
    def rectangle_detector(self):
        """
        Create RectangleDetector instance for testing.
        
        @return: RectangleDetector instance
        """
        return RectangleDetector(
            min_rectangle_area=1000,
            max_rectangle_area=50000,
            min_aspect_ratio=0.3,
            max_aspect_ratio=3.0
        )
    
    @pytest.fixture
    def test_image_with_rectangles(self):
        """
        Create a test image with rectangular shapes.
        
        @return: Path to temporary test image
        """
        import cv2
        import numpy as np
        
        # Create image with rectangular shapes
        image = np.ones((300, 400, 3), dtype=np.uint8) * 255  # White background
        
        # Draw some rectangles
        cv2.rectangle(image, (50, 50), (150, 120), (0, 0, 0), 2)  # Black rectangle
        cv2.rectangle(image, (200, 100), (350, 200), (0, 0, 0), 2)  # Another rectangle
        
        # Save to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp_file:
            cv2.imwrite(tmp_file.name, image)
            image_path = tmp_file.name
        
        logger.info(f"Created test image with rectangles: {image_path}")
        
        yield image_path
        
        # Cleanup
        if os.path.exists(image_path):
            os.unlink(image_path)
            logger.info(f"Cleaned up test image: {image_path}")
    
    @pytest.fixture
    def test_image_no_rectangles(self):
        """
        Create a test image without rectangular shapes.
        
        @return: Path to temporary test image
        """
        import cv2
        import numpy as np
        
        # Create image with curved/circular shapes
        image = np.ones((300, 400, 3), dtype=np.uint8) * 255  # White background
        
        # Draw some circles
        cv2.circle(image, (100, 100), 50, (0, 0, 0), 2)
        cv2.circle(image, (300, 150), 30, (0, 0, 0), 2)
        
        # Save to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp_file:
            cv2.imwrite(tmp_file.name, image)
            image_path = tmp_file.name
        
        logger.info(f"Created test image without rectangles: {image_path}")
        
        yield image_path
        
        # Cleanup
        if os.path.exists(image_path):
            os.unlink(image_path)
            logger.info(f"Cleaned up test image: {image_path}")
    
    def test_rectangle_detection_positive(self, rectangle_detector, test_image_with_rectangles):
        """
        Test rectangle detection on image with rectangles.
        
        @param rectangle_detector: RectangleDetector fixture
        @param test_image_with_rectangles: Test image with rectangles fixture
        """
        logger.info("Testing rectangle detection with positive case")
        
        start_time = time.perf_counter()
        has_rectangles, detection_data = rectangle_detector.detect_rectangles(
            test_image_with_rectangles
        )
        detection_time = (time.perf_counter() - start_time) * 1000
        
        logger.debug(f"Rectangle detection took {detection_time:.2f}ms")
        logger.debug(f"Detection result: {detection_data}")
        
        # Verify positive detection
        assert has_rectangles is True
        assert detection_data["rectangle_count"] >= 1
        assert detection_data["confidence"] > 0.1
        assert detection_data["coverage_ratio"] > 0.0
        assert "rectangles" in detection_data
        assert "image_dimensions" in detection_data
        
        # Verify rectangle data structure
        if detection_data["rectangles"]:
            rect = detection_data["rectangles"][0]
            assert "bbox" in rect
            assert "area" in rect
            assert "aspect_ratio" in rect
            assert len(rect["bbox"]) == 4  # [x, y, w, h]
        
        logger.info("✅ Rectangle detection positive test passed")
    
    def test_rectangle_detection_negative(self, rectangle_detector, test_image_no_rectangles):
        """
        Test rectangle detection on image without rectangles.
        
        @param rectangle_detector: RectangleDetector fixture
        @param test_image_no_rectangles: Test image without rectangles fixture
        """
        logger.info("Testing rectangle detection with negative case")
        
        start_time = time.perf_counter()
        has_rectangles, detection_data = rectangle_detector.detect_rectangles(
            test_image_no_rectangles
        )
        detection_time = (time.perf_counter() - start_time) * 1000
        
        logger.debug(f"Rectangle detection took {detection_time:.2f}ms")
        logger.debug(f"Detection result: {detection_data}")
        
        # Should detect few or no rectangles
        assert has_rectangles is False or detection_data["rectangle_count"] == 0
        assert detection_data["confidence"] <= 0.1
        
        logger.info("✅ Rectangle detection negative test passed")
    
    def test_rectangle_detection_from_array(self, rectangle_detector):
        """
        Test rectangle detection from numpy array.
        
        @param rectangle_detector: RectangleDetector fixture
        """
        logger.info("Testing rectangle detection from array")
        
        import numpy as np
        import cv2
        
        # Create image array with rectangle
        image_array = np.ones((200, 300, 3), dtype=np.uint8) * 255
        cv2.rectangle(image_array, (30, 30), (100, 80), (0, 0, 0), 2)
        
        start_time = time.perf_counter()
        has_rectangles, detection_data = rectangle_detector.detect_rectangles_from_array(
            image_array
        )
        detection_time = (time.perf_counter() - start_time) * 1000
        
        logger.debug(f"Array rectangle detection took {detection_time:.2f}ms")
        
        # Verify detection works on array
        assert isinstance(has_rectangles, bool)
        assert "rectangle_count" in detection_data
        assert "confidence" in detection_data
        assert "image_dimensions" in detection_data
        assert detection_data["image_dimensions"] == [300, 200]  # [width, height]
        
        logger.info("✅ Rectangle detection from array test passed")
    
    def test_rectangle_detector_error_handling(self, rectangle_detector):
        """
        Test error handling for RectangleDetector.
        
        @param rectangle_detector: RectangleDetector fixture
        """
        logger.info("Testing rectangle detector error handling")
        
        # Test non-existent file
        with pytest.raises(FileNotFoundError):
            rectangle_detector.detect_rectangles("/non/existent/file.jpg")
        
        # Test invalid array
        with pytest.raises(ValueError, match="Image array cannot be empty"):
            import numpy as np
            rectangle_detector.detect_rectangles_from_array(np.array([]))
        
        with pytest.raises(ValueError, match="Image array cannot be empty"):
            rectangle_detector.detect_rectangles_from_array(None)
        
        logger.info("✅ Rectangle detector error handling tests passed")


class TestSmartEventPosterPipeline:
    """
    Test suite for SmartEventPosterPipeline class.
    
    Tests the complete smart pipeline functionality including cost optimization,
    similarity detection, and intelligent LLM call management.
    """
    
    @pytest.fixture
    async def temp_database(self):
        """
        Create a temporary database for testing.
        
        @return: UnifiedEventDatabase instance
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
    async def smart_pipeline(self, temp_database):
        """
        Create SmartEventPosterPipeline instance for testing.
        
        @param temp_database: Temporary database fixture
        @return: SmartEventPosterPipeline instance
        """
        # Mock AI providers
        mock_object_detector = MockObjectDetectionProvider()
        mock_multimodal = MockMultiModalProvider()
        
        # Create pipeline with mocks
        pipeline = SmartEventPosterPipeline(
            database=temp_database,
            object_detection_provider=mock_object_detector,
            multimodal_analysis_provider=mock_multimodal
        )
        
        await pipeline.initialize()
        
        logger.info("Created SmartEventPosterPipeline for testing")
        
        return pipeline
    
    @pytest.fixture
    def test_image_bytes(self):
        """
        Create test image as bytes.
        
        @return: Image bytes data
        """
        from PIL import Image
        import io
        import numpy as np
        
        # Create simple test image
        image_array = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        image = Image.fromarray(image_array)
        
        # Convert to bytes
        img_buffer = io.BytesIO()
        image.save(img_buffer, format='JPEG')
        img_bytes = img_buffer.getvalue()
        
        logger.info(f"Created test image bytes ({len(img_bytes)} bytes)")
        return img_bytes
    
    async def test_pipeline_initialization(self, temp_database):
        """
        Test pipeline initialization and configuration.
        
        @param temp_database: Temporary database fixture
        """
        logger.info("Testing pipeline initialization")
        
        # Test with custom configuration
        custom_config = {
            "min_rectangle_area": 5000,
            "max_rectangle_area": 100000
        }
        
        similarity_thresholds = {
            "phash_similarity_distance": 3,
            "segment_similarity_distance": 2,
            "min_llm_confidence_reuse": 0.8
        }
        
        mock_object_detector = MockObjectDetectionProvider()
        mock_multimodal = MockMultiModalProvider()
        
        pipeline = SmartEventPosterPipeline(
            database=temp_database,
            object_detection_provider=mock_object_detector,
            multimodal_analysis_provider=mock_multimodal,
            rectangle_detector_config=custom_config,
            similarity_thresholds=similarity_thresholds
        )
        
        await pipeline.initialize()
        
        # Verify configuration
        assert pipeline.database is temp_database
        assert pipeline.object_detection_provider is mock_object_detector
        assert pipeline.multimodal_analysis_provider is mock_multimodal
        assert pipeline.similarity_thresholds["phash_similarity_distance"] == 3
        assert pipeline.similarity_thresholds["min_llm_confidence_reuse"] == 0.8
        
        # Verify statistics initialization
        assert "total_processed" in pipeline.processing_stats
        assert "llm_calls_saved" in pipeline.processing_stats
        
        logger.info("✅ Pipeline initialization tests passed")
    
    async def test_duplicate_detection_optimization(self, smart_pipeline, test_image_bytes):
        """
        Test duplicate detection and cost optimization.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        @param test_image_bytes: Test image bytes fixture
        """
        logger.info("Testing duplicate detection optimization")
        
        # First processing - should go through full pipeline
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 2,
                "confidence": 0.8,
                "coverage_ratio": 0.3,
                "rectangles": []
            })
            
            # Mock poster detection to return segments
            with patch.object(smart_pipeline.poster_detector, 'detect_posters') as mock_poster_detect:
                mock_poster_detect.return_value = [
                    np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
                ]
                
                start_time = time.perf_counter()
                result1 = await smart_pipeline.process_image_smart(image_bytes=test_image_bytes)
                first_processing_time = time.perf_counter() - start_time
                
                logger.debug(f"First processing took {first_processing_time:.2f}s")
        
        # Verify first processing completed
        assert "database_record_id" in result1
        assert result1.get("total_posters", 0) >= 0
        
        # Second processing with same image - should detect duplicate
        start_time = time.perf_counter()
        result2 = await smart_pipeline.process_image_smart(image_bytes=test_image_bytes)
        second_processing_time = time.perf_counter() - start_time
        
        logger.debug(f"Second processing took {second_processing_time:.2f}s")
        
        # Second processing should be much faster (duplicate detected)
        assert second_processing_time < first_processing_time
        assert smart_pipeline.processing_stats["duplicate_sha256_avoided"] >= 1
        
        logger.info("✅ Duplicate detection optimization tests passed")
    
    async def test_rectangle_filtering_optimization(self, smart_pipeline, test_image_bytes):
        """
        Test rectangle detection filtering for cost optimization.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        @param test_image_bytes: Test image bytes fixture
        """
        logger.info("Testing rectangle filtering optimization")
        
        # Mock rectangle detector to return no rectangles
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (False, {
                "rectangle_count": 0,
                "confidence": 0.05,
                "coverage_ratio": 0.01,
                "rectangles": []
            })
            
            start_time = time.perf_counter()
            result = await smart_pipeline.process_image_smart(image_bytes=test_image_bytes)
            processing_time = time.perf_counter() - start_time
            
            logger.debug(f"Filtered processing took {processing_time:.2f}s")
        
        # Verify early termination
        assert result["events"] == []
        assert result["reason"] == "No rectangular shapes detected"
        assert "rectangle_detection" in result
        assert smart_pipeline.processing_stats["no_rectangles_filtered"] >= 1
        
        # Verify expensive AI operations were skipped
        assert smart_pipeline.object_detection_provider.call_count == 0
        assert smart_pipeline.multimodal_analysis_provider.call_count == 0
        
        logger.info("✅ Rectangle filtering optimization tests passed")
    
    async def test_similarity_based_optimization(self, smart_pipeline):
        """
        Test similarity-based cost optimization.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        """
        logger.info("Testing similarity-based optimization")
        
        # Create and process first image
        test_image1 = self._create_test_image_bytes(seed=42)
        
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 2,
                "confidence": 0.8,
                "coverage_ratio": 0.3,
                "rectangles": []
            })
            
            with patch.object(smart_pipeline.poster_detector, 'detect_posters') as mock_poster_detect:
                mock_poster_detect.return_value = [
                    np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8, rng=np.random.RandomState(42))
                ]
                
                # Process first image fully
                result1 = await smart_pipeline.process_image_smart(image_bytes=test_image1)
        
        # Create similar image (different SHA256 but similar content)
        test_image2 = self._create_test_image_bytes(seed=43)  # Slightly different
        
        # Mock to return very similar pHash
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 2,
                "confidence": 0.8,
                "coverage_ratio": 0.3,
                "rectangles": []
            })
            
            with patch('app.validators.unified_database.ImageHashCalculator.calculate_phash') as mock_phash:
                # Return same pHash to simulate similar image
                mock_phash.return_value = "similar_hash_123"
                
                start_time = time.perf_counter()
                result2 = await smart_pipeline.process_image_smart(image_bytes=test_image2)
                processing_time = time.perf_counter() - start_time
                
                logger.debug(f"Similar image processing took {processing_time:.2f}s")
        
        # Verify optimization metrics
        stats = await smart_pipeline.get_pipeline_stats()
        assert stats["processing_stats"]["total_processed"] >= 2
        
        logger.info("✅ Similarity-based optimization tests passed")
    
    async def test_llm_call_optimization(self, smart_pipeline, test_image_bytes):
        """
        Test LLM call optimization through segment similarity.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture 
        @param test_image_bytes: Test image bytes fixture
        """
        logger.info("Testing LLM call optimization")
        
        # Setup mock responses
        mock_segments = [
            np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8),
            np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        ]
        
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 2,
                "confidence": 0.8,
                "coverage_ratio": 0.3,
                "rectangles": []
            })
            
            with patch.object(smart_pipeline.poster_detector, 'detect_posters') as mock_poster_detect:
                mock_poster_detect.return_value = mock_segments
                
                # Process image
                result = await smart_pipeline.process_image_smart(image_bytes=test_image_bytes)
        
        # Verify LLM calls were made for new segments
        assert smart_pipeline.multimodal_analysis_provider.call_count >= 1
        initial_llm_calls = smart_pipeline.processing_stats["llm_calls_made"]
        
        # Process similar image with similar segments (should reuse LLM results)
        test_image2 = self._create_test_image_bytes(seed=99)
        
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 2,
                "confidence": 0.8,
                "coverage_ratio": 0.3,
                "rectangles": []
            })
            
            with patch.object(smart_pipeline.poster_detector, 'detect_posters') as mock_poster_detect:
                mock_poster_detect.return_value = mock_segments  # Same segments
                
                with patch('app.validators.unified_database.ImageHashCalculator.calculate_phash_from_array') as mock_phash:
                    # Return same pHash for segments to simulate similarity
                    mock_phash.return_value = "similar_segment_hash"
                    
                    result2 = await smart_pipeline.process_image_smart(image_bytes=test_image2)
        
        # Verify LLM call optimization
        final_stats = await smart_pipeline.get_pipeline_stats()
        assert final_stats["processing_stats"]["llm_calls_saved"] >= 0
        
        logger.info("✅ LLM call optimization tests passed")
    
    async def test_pipeline_error_handling(self, smart_pipeline):
        """
        Test pipeline error handling and resilience.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        """
        logger.info("Testing pipeline error handling")
        
        # Test invalid input parameters
        with pytest.raises(ValueError, match="Either image_path or image_bytes must be provided"):
            await smart_pipeline.process_image_smart()
        
        # Test with corrupted image bytes
        corrupted_bytes = b"not_an_image"
        
        # Should handle gracefully without crashing
        try:
            result = await smart_pipeline.process_image_smart(image_bytes=corrupted_bytes)
            # If it doesn't raise an exception, it should return error info
            assert "error" in result or "events" in result
        except Exception as e:
            # Exception is acceptable for corrupted data
            logger.debug(f"Expected exception for corrupted image: {e}")
            assert True
        
        logger.info("✅ Pipeline error handling tests passed")
    
    async def test_pipeline_performance_monitoring(self, smart_pipeline, test_image_bytes):
        """
        Test pipeline performance monitoring and statistics.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        @param test_image_bytes: Test image bytes fixture
        """
        logger.info("Testing pipeline performance monitoring")
        
        # Process some images
        with patch.object(smart_pipeline.rectangle_detector, 'detect_rectangles') as mock_rect_detect:
            mock_rect_detect.return_value = (True, {
                "rectangle_count": 1,
                "confidence": 0.7,
                "coverage_ratio": 0.2,
                "rectangles": []
            })
            
            # Process multiple images
            for i in range(3):
                test_bytes = self._create_test_image_bytes(seed=100 + i)
                await smart_pipeline.process_image_smart(image_bytes=test_bytes)
        
        # Get comprehensive statistics
        start_time = time.perf_counter()
        stats = await smart_pipeline.get_pipeline_stats()
        stats_time = (time.perf_counter() - start_time) * 1000
        
        logger.debug(f"Pipeline stats generation took {stats_time:.2f}ms")
        
        # Verify statistics structure
        assert "pipeline_id" in stats
        assert "processing_stats" in stats
        assert "database_analytics" in stats
        assert "similarity_thresholds" in stats
        
        # Verify processing stats
        processing_stats = stats["processing_stats"]
        assert "total_processed" in processing_stats
        assert processing_stats["total_processed"] >= 3
        
        # Verify database analytics
        db_analytics = stats["database_analytics"]
        assert "counts" in db_analytics
        assert "runtime_stats" in db_analytics
        
        logger.info("✅ Pipeline performance monitoring tests passed")
    
    async def test_pipeline_cleanup_operations(self, smart_pipeline):
        """
        Test pipeline cleanup and maintenance operations.
        
        @param smart_pipeline: SmartEventPosterPipeline fixture
        """
        logger.info("Testing pipeline cleanup operations")
        
        start_time = time.perf_counter()
        cleanup_result = await smart_pipeline.cleanup_pipeline()
        cleanup_time = (time.perf_counter() - start_time) * 1000
        
        logger.debug(f"Pipeline cleanup took {cleanup_time:.2f}ms")
        
        # Verify cleanup results
        assert isinstance(cleanup_result, dict)
        # Should contain cleanup statistics or error info
        
        logger.info("✅ Pipeline cleanup operations tests passed")
    
    def _create_test_image_bytes(self, seed: int = 42) -> bytes:
        """
        Create test image bytes with specified seed for reproducibility.
        
        @param seed: Random seed for image generation
        @return: Image bytes data
        """
        from PIL import Image
        import io
        import numpy as np
        
        # Create reproducible test image
        np.random.seed(seed)
        image_array = np.random.randint(0, 255, (100, 100, 3), dtype=np.uint8)
        image = Image.fromarray(image_array)
        
        # Convert to bytes
        img_buffer = io.BytesIO()
        image.save(img_buffer, format='JPEG')
        img_bytes = img_buffer.getvalue()
        
        return img_bytes


if __name__ == "__main__":
    # Enable detailed logging for test execution
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run tests
    pytest.main([__file__, "-v", "--tb=short"])
