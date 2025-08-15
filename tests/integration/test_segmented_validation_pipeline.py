"""
Integration Tests for Segmented Poster Validation Pipeline

End-to-end integration tests for the complete poster processing pipeline
with the new segmented poster validation functionality enabled.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import pytest
import numpy as np
import cv2
import asyncio
import tempfile
import os
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Dict, Any, List

# Import pipeline and validation components
from app.pipeline import EventPosterPipeline
from app.validators import (
    SegmentedPosterValidator,
    ValidationConfig,
    InMemorySegmentedHashDatabase
)
from app.processors import ImageProcessor
from app.core.ai_interfaces import AIProviderFactory


class MockAIProviderFactory(AIProviderFactory):
    """Mock AI provider factory for testing."""
    
    def create_object_detector(self, config: Dict[str, Any]):
        """Create mock object detector."""
        mock_detector = AsyncMock()
        
        # Mock successful poster detection
        async def mock_detect_objects(image_data, confidence_threshold=0.5, max_detections=10):
            response = Mock()
            response.success = True
            response.content = '{"detections": [{"class": "poster", "confidence": 0.9, "bbox": [100, 100, 400, 300]}]}'
            response.usage = Mock()
            response.usage.model_name = "mock-detector"
            response.usage.__dict__ = {"input_tokens": 100, "output_tokens": 50}
            return response
            
        mock_detector.detect_objects = mock_detect_objects
        return mock_detector
    
    def create_multimodal_analyzer(self, config: Dict[str, Any]):
        """Create mock multimodal analyzer."""
        mock_analyzer = AsyncMock()
        
        # Mock successful analysis
        async def mock_analyze_image_with_prompt(image_data, prompt, temperature=0.1, max_tokens=4000):
            response = Mock()
            response.success = True
            response.content = '''
            {
                "eventName": "Mock Concert Event",
                "categories": ["Music"],
                "artists": ["Mock Artist"],
                "venue": {"name": "Mock Venue", "address": "123 Mock St"},
                "date": {"rawText": "Dec 25, 2024", "iso_startDate": "2024-12-25", "iso_endDate": null, "recurrenceRule": null},
                "time": {"rawText": "8:00 PM", "iso_24h": "20:00"},
                "price": {"rawText": "$25", "amount": 25.0, "currency": "USD", "isFree": false},
                "ticketing": {"platform": null, "url": null},
                "contactInfo": {"website": null, "email": null, "socialMedia": []},
                "sponsors": [],
                "qrCodeURL": null,
                "fullExtractedText": "Mock Concert Event by Mock Artist at Mock Venue",
                "detectedLanguage": "en",
                "extractionConfidence": 0.95
            }
            '''
            response.usage = Mock()
            response.usage.model_name = "mock-analyzer"
            response.usage.__dict__ = {"input_tokens": 1000, "output_tokens": 200}
            return response
            
        mock_analyzer.analyze_image_with_prompt = mock_analyze_image_with_prompt
        return mock_analyzer


class TestSegmentedValidationIntegration:
    """Integration tests for segmented validation in the complete pipeline."""
    
    @pytest.fixture
    def mock_ai_factory(self):
        """Create mock AI provider factory."""
        return MockAIProviderFactory()
    
    @pytest.fixture
    def validation_config(self):
        """Create validation configuration for testing."""
        return ValidationConfig(
            MIN_POSTER_SIZE=100,
            MAX_POSTER_SIZE=2000,
            BLUR_THRESHOLD=30.0,  # Lower threshold for synthetic images
            CONTRAST_THRESHOLD=20,
            MIN_TEXT_DENSITY_SCORE=0.1,  # Lower threshold for synthetic images
            POSTER_PHASH_TOLERANCE=3,
            ENABLE_ENHANCEMENT=True,
            LOG_DETAILED_METRICS=True
        )
    
    @pytest.fixture 
    def temp_db_path(self):
        """Create temporary database path."""
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.db')
        temp_file.close()
        yield temp_file.name
        # Cleanup
        if os.path.exists(temp_file.name):
            os.unlink(temp_file.name)
    
    @pytest.fixture
    def pipeline_with_segmented_validation(self, mock_ai_factory, validation_config, temp_db_path):
        """Create pipeline with segmented validation enabled."""
        # Mock the hash database setup to avoid file system issues
        with patch('app.validators.SegmentedHashDatabase') as mock_db_class:
            mock_db_instance = AsyncMock(spec=InMemorySegmentedHashDatabase)
            mock_db_class.return_value = mock_db_instance
            
            # Setup mock database responses
            mock_db_instance.find_similar_poster_segments.return_value = []  # No duplicates
            mock_db_instance.store_segmented_poster_hash.return_value = True
            
            pipeline = EventPosterPipeline(
                ai_provider_factory=mock_ai_factory,
                enable_preprocessing=False,  # Skip pre-processing for simplicity
                enable_segmented_validation=True,
                segmented_poster_validator_config=validation_config.__dict__
            )
            
            # Ensure the validator was created
            assert pipeline.segmented_poster_validator is not None
            
            return pipeline, mock_db_instance
    
    @pytest.fixture
    def pipeline_without_segmented_validation(self, mock_ai_factory):
        """Create pipeline without segmented validation for comparison."""
        pipeline = EventPosterPipeline(
            ai_provider_factory=mock_ai_factory,
            enable_preprocessing=False,
            enable_segmented_validation=False
        )
        
        assert pipeline.segmented_poster_validator is None
        
        return pipeline
    
    @pytest.fixture
    def sample_poster_image(self):
        """Create a high-quality sample poster image."""
        # Create realistic poster-like image
        image = np.zeros((600, 400, 3), dtype=np.uint8)
        
        # Background gradient
        for y in range(600):
            for x in range(400):
                image[y, x] = [240 - y//10, 240 - x//8, 240]
        
        # Title area
        cv2.rectangle(image, (50, 80), (350, 150), (30, 30, 30), -1)
        
        # Artist info
        cv2.rectangle(image, (80, 180), (320, 220), (60, 60, 60), -1)
        
        # Venue and date info
        for i in range(4):
            y = 260 + i * 30
            cv2.rectangle(image, (70, y), (330, y + 20), (100, 100, 100), -1)
        
        # Add some realistic noise
        noise = np.random.randint(0, 15, image.shape, dtype=np.uint8)
        image = cv2.addWeighted(image, 0.95, noise, 0.05, 0)
        
        return image
    
    @pytest.fixture
    def poor_quality_poster(self):
        """Create a poor quality poster that should fail validation."""
        # Very small, blurry, low contrast image
        image = np.ones((80, 80, 3), dtype=np.uint8) * 128
        image = cv2.GaussianBlur(image, (21, 21), 10)  # Heavy blur
        return image
    
    def create_image_bytes(self, image: np.ndarray) -> bytes:
        """Convert numpy image to bytes."""
        _, buffer = cv2.imencode('.jpg', image)
        return buffer.tobytes()
    
    @pytest.mark.asyncio
    async def test_pipeline_with_segmented_validation_success(self, pipeline_with_segmented_validation, sample_poster_image):
        """Test complete pipeline with successful segmented validation."""
        pipeline, mock_db = pipeline_with_segmented_validation
        
        # Process image through pipeline
        image_bytes = self.create_image_bytes(sample_poster_image)
        result = await pipeline.process_image(image_bytes=image_bytes, user_id="test_user")
        
        # Verify pipeline completed successfully
        assert "events" in result
        assert len(result["events"]) > 0
        assert result["total_posters"] == 1
        assert result["successful_extractions"] == 1
        assert result["failed_extractions"] == 0
        
        # Verify segmented validation statistics
        assert "segmented_validation_stats" in result
        segmented_stats = result["segmented_validation_stats"]
        assert segmented_stats["enabled"] is True
        assert segmented_stats["passed"] == 1
        assert segmented_stats["failed"] == 0
        assert segmented_stats["duplicates_filtered"] == 0
        assert segmented_stats["enhanced_posters"] == 1  # Enhancement should be applied
        
        # Verify event data includes validation metadata
        event = result["events"][0]
        assert "segmented_validation" in event
        validation_metadata = event["segmented_validation"]
        assert validation_metadata["passed"] is True
        assert validation_metadata["enhanced"] is True
        assert "validation_time_ms" in validation_metadata
        assert "quality_metrics" in validation_metadata
        assert "perceptual_hash" in validation_metadata
    
    @pytest.mark.asyncio
    async def test_pipeline_with_segmented_validation_failure(self, pipeline_with_segmented_validation, poor_quality_poster):
        """Test pipeline with segmented validation failure."""
        pipeline, mock_db = pipeline_with_segmented_validation
        
        # Process poor quality image
        image_bytes = self.create_image_bytes(poor_quality_poster)
        result = await pipeline.process_image(image_bytes=image_bytes, user_id="test_user")
        
        # Verify pipeline handled validation failure gracefully
        assert "events" in result
        assert result["total_posters"] == 1
        assert result["successful_extractions"] == 0
        assert result["failed_extractions"] == 1
        
        # Verify segmented validation statistics show failure
        segmented_stats = result["segmented_validation_stats"]
        assert segmented_stats["enabled"] is True
        assert segmented_stats["passed"] == 0
        assert segmented_stats["failed"] == 1
        assert segmented_stats["duplicates_filtered"] == 0
    
    @pytest.mark.asyncio
    async def test_pipeline_duplicate_detection(self, pipeline_with_segmented_validation, sample_poster_image):
        """Test duplicate detection in segmented validation."""
        pipeline, mock_db = pipeline_with_segmented_validation
        
        # Configure database to return a duplicate match
        from app.validators.segmented_hash_database import SimilarPosterMatch
        from datetime import datetime
        
        duplicate_match = SimilarPosterMatch(
            hash="existing_hash",
            distance=1,  # Close match
            source_image_hash="other_source",
            detection_confidence=0.8,
            quality_score=0.9,
            created_at=datetime.now(),
            poster_index=0
        )
        mock_db.find_similar_poster_segments.return_value = [duplicate_match]
        
        # Process image
        image_bytes = self.create_image_bytes(sample_poster_image)
        result = await pipeline.process_image(image_bytes=image_bytes, user_id="test_user")
        
        # Verify duplicate was detected and filtered
        assert result["total_posters"] == 1
        assert result["successful_extractions"] == 0  # Filtered as duplicate
        
        segmented_stats = result["segmented_validation_stats"]
        assert segmented_stats["passed"] == 1  # Passed validation
        assert segmented_stats["duplicates_filtered"] == 1  # But filtered as duplicate
    
    @pytest.mark.asyncio
    async def test_pipeline_comparison_with_without_validation(self, sample_poster_image):
        """Compare pipeline performance with and without segmented validation."""
        mock_ai_factory = MockAIProviderFactory()
        
        # Pipeline without validation
        pipeline_without = EventPosterPipeline(
            ai_provider_factory=mock_ai_factory,
            enable_preprocessing=False,
            enable_segmented_validation=False
        )
        
        # Pipeline with validation (using in-memory database)
        with patch('app.validators.SegmentedHashDatabase', InMemorySegmentedHashDatabase):
            pipeline_with = EventPosterPipeline(
                ai_provider_factory=mock_ai_factory,
                enable_preprocessing=False,
                enable_segmented_validation=True
            )
            
            # Initialize the in-memory database
            await pipeline_with.segmented_poster_validator.hash_database.initialize_database()
        
        image_bytes = self.create_image_bytes(sample_poster_image)
        
        # Process with both pipelines
        result_without = await pipeline_without.process_image(image_bytes=image_bytes, user_id="test_user")
        result_with = await pipeline_with.process_image(image_bytes=image_bytes, user_id="test_user")
        
        # Both should succeed
        assert len(result_without["events"]) > 0
        assert len(result_with["events"]) > 0
        
        # Pipeline with validation should have additional metadata
        assert "segmented_validation_stats" not in result_without
        assert "segmented_validation_stats" in result_with
        
        # Events should have validation metadata in enhanced pipeline
        assert "segmented_validation" not in result_without["events"][0]
        assert "segmented_validation" in result_with["events"][0]
        
        # Processing time might be slightly higher with validation but should be reasonable
        time_without = result_without["processing_time"]
        time_with = result_with["processing_time"]
        time_increase = time_with - time_without
        
        # Validation should add less than 1 second overhead
        assert time_increase < 1.0
    
    @pytest.mark.asyncio
    async def test_pipeline_error_handling_validation_failure(self, mock_ai_factory, sample_poster_image):
        """Test pipeline error handling when validation system fails."""
        
        # Create pipeline with validation but mock database to fail
        with patch('app.validators.SegmentedHashDatabase') as mock_db_class:
            mock_db_instance = AsyncMock()
            mock_db_class.return_value = mock_db_instance
            
            # Mock database initialization failure
            mock_db_instance.initialize_database.side_effect = Exception("Database connection failed")
            
            # Pipeline should initialize but disable validation due to error
            pipeline = EventPosterPipeline(
                ai_provider_factory=mock_ai_factory,
                enable_preprocessing=False,
                enable_segmented_validation=True
            )
            
            # Validation should be disabled due to initialization failure
            assert pipeline.enable_segmented_validation is False
            assert pipeline.segmented_poster_validator is None
            
            # Pipeline should still work without validation
            image_bytes = self.create_image_bytes(sample_poster_image)
            result = await pipeline.process_image(image_bytes=image_bytes, user_id="test_user")
            
            assert len(result["events"]) > 0
            assert result["segmented_validation_stats"]["enabled"] is False
    
    @pytest.mark.asyncio
    async def test_pipeline_multiple_posters_with_validation(self, mock_ai_factory, sample_poster_image):
        """Test pipeline with multiple posters and validation."""
        
        # Mock AI factory to return multiple poster detections
        class MultiPosterAIFactory(MockAIProviderFactory):
            def create_object_detector(self, config):
                mock_detector = AsyncMock()
                
                async def mock_detect_multiple_objects(image_data, confidence_threshold=0.5, max_detections=10):
                    response = Mock()
                    response.success = True
                    response.content = '''
                    {
                        "detections": [
                            {"class": "poster", "confidence": 0.9, "bbox": [50, 50, 200, 300]},
                            {"class": "poster", "confidence": 0.8, "bbox": [250, 50, 400, 300]}
                        ]
                    }
                    '''
                    response.usage = Mock()
                    response.usage.model_name = "mock-detector"
                    response.usage.__dict__ = {"input_tokens": 100, "output_tokens": 50}
                    return response
                    
                mock_detector.detect_objects = mock_detect_multiple_objects
                return mock_detector
        
        # Create pipeline with validation
        with patch('app.validators.SegmentedHashDatabase', InMemorySegmentedHashDatabase):
            pipeline = EventPosterPipeline(
                ai_provider_factory=MultiPosterAIFactory(),
                enable_preprocessing=False,
                enable_segmented_validation=True
            )
            
            await pipeline.segmented_poster_validator.hash_database.initialize_database()
        
        # Process image with multiple posters
        image_bytes = self.create_image_bytes(sample_poster_image)
        result = await pipeline.process_image(image_bytes=image_bytes, user_id="test_user")
        
        # Should detect and validate multiple posters
        assert result["total_posters"] == 2
        assert result["successful_extractions"] >= 1  # At least one should succeed
        
        # Check validation stats for multiple posters
        segmented_stats = result["segmented_validation_stats"]
        assert segmented_stats["enabled"] is True
        assert segmented_stats["passed"] >= 1
    
    @pytest.mark.asyncio
    async def test_configuration_integration(self, mock_ai_factory):
        """Test that configuration system properly integrates with validation."""
        
        # Test with custom configuration
        custom_config = {
            "MIN_POSTER_SIZE": 150,
            "BLUR_THRESHOLD": 60.0,
            "ENABLE_ENHANCEMENT": False,
            "LOG_DETAILED_METRICS": True
        }
        
        with patch('app.validators.SegmentedHashDatabase', InMemorySegmentedHashDatabase):
            pipeline = EventPosterPipeline(
                ai_provider_factory=mock_ai_factory,
                enable_preprocessing=False,
                enable_segmented_validation=True,
                segmented_poster_validator_config=custom_config
            )
        
        # Verify configuration was applied
        validator_config = pipeline.segmented_poster_validator.get_processor_config()
        assert validator_config.MIN_POSTER_SIZE == 150
        assert validator_config.BLUR_THRESHOLD == 60.0
        assert validator_config.ENABLE_ENHANCEMENT is False
        assert validator_config.LOG_DETAILED_METRICS is True


class TestPerformanceAndScalability:
    """Test performance and scalability of segmented validation."""
    
    @pytest.mark.asyncio
    async def test_validation_performance_benchmark(self):
        """Benchmark validation performance."""
        from app.validators import SegmentedPosterValidator, ValidationConfig, InMemorySegmentedHashDatabase
        
        # Setup validator
        hash_db = InMemorySegmentedHashDatabase()
        await hash_db.initialize_database()
        
        config = ValidationConfig(LOG_DETAILED_METRICS=True)
        validator = SegmentedPosterValidator(hash_database=hash_db, config=config)
        
        # Create test images of different sizes
        test_images = [
            np.random.randint(0, 255, (300, 200, 3), dtype=np.uint8),   # Small
            np.random.randint(0, 255, (600, 400, 3), dtype=np.uint8),   # Medium
            np.random.randint(0, 255, (1200, 800, 3), dtype=np.uint8),  # Large
        ]
        
        # Add some structure to images to pass validation
        for img in test_images:
            cv2.rectangle(img, (10, 10), (img.shape[1]-10, img.shape[0]//3), (100, 100, 100), -1)
            cv2.rectangle(img, (20, img.shape[0]//2), (img.shape[1]-20, img.shape[0]-20), (150, 150, 150), -1)
        
        # Benchmark validation times
        total_time = 0
        successful_validations = 0
        
        for i, img in enumerate(test_images):
            metadata = {"source_image_hash": f"perf_test_{i}", "poster_index": i}
            
            start_time = asyncio.get_event_loop().time()
            result = await validator.validate_segmented_poster(img, metadata)
            end_time = asyncio.get_event_loop().time()
            
            validation_time = (end_time - start_time) * 1000  # Convert to ms
            total_time += validation_time
            
            if result.is_valid:
                successful_validations += 1
            
            # Each validation should complete in reasonable time
            assert validation_time < 2000  # Less than 2 seconds
            
            print(f"Image {i+1} ({img.shape}): {validation_time:.1f}ms, valid: {result.is_valid}")
        
        avg_time = total_time / len(test_images)
        print(f"Average validation time: {avg_time:.1f}ms")
        print(f"Successful validations: {successful_validations}/{len(test_images)}")
        
        # Performance assertions
        assert avg_time < 1000  # Average should be under 1 second
        assert successful_validations >= 1  # At least some should pass


if __name__ == "__main__":
    # Allow running tests directly
    pytest.main([__file__, "-v"])
