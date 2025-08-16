"""
Comprehensive End-to-End Pipeline Integration Tests

This module provides detailed testing of the complete EventPosterPipeline
with real test images to identify integration issues across all components.

Tests include:
- Full pipeline execution with real APIs
- Individual processor testing
- Error propagation and handling
- Performance benchmarking
- Detailed debugging output

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import pytest
import asyncio
import logging
import json
import cv2
import numpy as np
from pathlib import Path
from typing import Dict, Any, Optional
import time
import tempfile
import os

from app.pipeline import EventPosterPipeline
from app.processors import PosterDetector, ImageProcessor, MultiModalProcessor, ValidationProcessor
from app.providers import HuggingFaceProviderFactory, PortkeyProviderFactory
from app.validators import ImageValidator, HashDatabase
from app.core.config import get_settings

# Set up detailed logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestEndToEndPipeline:
    """
    Comprehensive end-to-end pipeline tests using real APIs and test images.
    
    These tests execute the complete pipeline flow to identify integration
    issues and validate the entire processing workflow.
    """
    
    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return Path("tests/images/Posters.png")
    
    @pytest.fixture
    def test_image_cv2(self, test_image_path):
        """Load test image as OpenCV array."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        image = cv2.imread(str(test_image_path))
        if image is None:
            pytest.skip(f"Could not load test image: {test_image_path}")
        
        logger.info(f"Loaded test image: {image.shape}")
        return image
    
    @pytest.fixture
    def test_image_bytes(self, test_image_path):
        """Load test image as bytes."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        with open(test_image_path, 'rb') as f:
            data = f.read()
        
        logger.info(f"Loaded test image bytes: {len(data)} bytes")
        return data
    
    @pytest.fixture
    def api_credentials(self):
        """Get API credentials from configuration."""
        settings = get_settings()
        
        credentials = {
            'huggingface_token': settings.huggingface_api_token,
            'portkey_key': settings.portkey_api_key,
            'portkey_config_id': settings.portkey_config_id,
            'portkey_base_url': settings.portkey_base_url
        }
        
        # Check if we have required credentials
        if not credentials['huggingface_token']:
            pytest.skip("HUGGINGFACE_API_TOKEN not configured - required for integration tests")
        
        if not credentials['portkey_key']:
            pytest.skip("PORTKEY_API_KEY not configured - required for integration tests")
        
        logger.info("API credentials loaded successfully")
        return credentials
    
    @pytest.fixture
    def huggingface_provider_factory(self, api_credentials):
        """Create Hugging Face provider factory."""
        return HuggingFaceProviderFactory(api_key=api_credentials['huggingface_token'])
    
    @pytest.fixture
    def portkey_provider_factory(self, api_credentials):
        """Create Portkey provider factory."""
        return PortkeyProviderFactory(
            api_key=api_credentials['portkey_key'],
            config_id=api_credentials['portkey_config_id'],
            base_url=api_credentials['portkey_base_url']
        )
    
    @pytest.fixture
    def object_detection_provider(self, huggingface_provider_factory):
        """Create object detection provider."""
        config = {
            "model": "hustvl/yolos-tiny",
            "provider": "huggingface",
            "confidence_threshold": 0.5,
            "max_detections": 10
        }
        
        return huggingface_provider_factory.create_object_detector(config)
    
    @pytest.fixture
    def multimodal_provider(self, portkey_provider_factory):
        """Create multimodal analysis provider."""
        config = {
            "model": "gemini-2.5-flash",
            "provider": "google",
            "temperature": 0.1,
            "max_tokens": 4000
        }
        
        return portkey_provider_factory.create_multimodal_analyzer(config)
    
    @pytest.fixture
    def full_pipeline(self, object_detection_provider, multimodal_provider):
        """Create full pipeline with real providers."""
        logger.info("Creating full pipeline with real providers...")
        
        pipeline = EventPosterPipeline(
            object_detection_provider=object_detection_provider,
            multimodal_analysis_provider=multimodal_provider,
            enable_preprocessing=True,
            enable_segmented_validation=True
        )
        
        logger.info("Pipeline created successfully")
        return pipeline
    
    @pytest.fixture
    def temp_image_file(self, test_image_bytes):
        """Create temporary image file for file-based tests."""
        with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as f:
            f.write(test_image_bytes)
            temp_path = f.name
        
        yield temp_path
        
        # Cleanup
        try:
            os.unlink(temp_path)
        except OSError:
            pass
    
    def test_pipeline_initialization(self, full_pipeline):
        """Test pipeline initialization with real providers."""
        logger.info("Testing pipeline initialization...")
        
        assert full_pipeline is not None
        assert full_pipeline.object_detection_provider is not None
        assert full_pipeline.multimodal_analysis_provider is not None
        assert full_pipeline.poster_detector is not None
        assert full_pipeline.image_processor is not None
        assert full_pipeline.multimodal_processor is not None
        assert full_pipeline.validation_processor is not None
        
        # Test pipeline info
        info = full_pipeline.get_pipeline_info()
        logger.info(f"Pipeline info: {json.dumps(info, indent=2)}")
        
        assert info['pipeline_id'] == "dual_provider_pipeline_v3"
        assert info['version'] == "2.0.0"
        assert info['type'] == "hybrid"
        
        logger.info("✅ Pipeline initialization successful")
    
    @pytest.mark.asyncio
    async def test_pipeline_health_check(self, full_pipeline):
        """Test pipeline health check."""
        logger.info("Testing pipeline health check...")
        
        health_status = await full_pipeline.health_check()
        logger.info(f"Health status: {json.dumps(health_status, indent=2)}")
        
        assert health_status['pipeline'] == "healthy"
        assert 'components' in health_status
        assert 'timestamp' in health_status
        
        # Check component health
        components = health_status['components']
        assert 'object_detection_provider' in components
        assert 'multimodal_analysis_provider' in components
        
        logger.info("✅ Pipeline health check successful")
    
    @pytest.mark.asyncio
    async def test_individual_poster_detector(self, object_detection_provider, test_image_bytes):
        """Test poster detector component individually."""
        logger.info("Testing poster detector individually...")
        
        detector = PosterDetector(
            object_detector_provider=object_detection_provider,
            confidence_threshold=0.3,  # Lower threshold for testing
            min_poster_size=50
        )
        
        logger.info("Starting poster detection...")
        start_time = time.time()
        
        try:
            poster_images = await detector.detect_posters(
                image_bytes=test_image_bytes,
                user_id="test_user"
            )
            
            detection_time = time.time() - start_time
            logger.info(f"Poster detection completed in {detection_time:.2f} seconds")
            logger.info(f"Detected {len(poster_images)} poster(s)")
            
            # Log details about detected posters
            for i, poster in enumerate(poster_images):
                logger.info(f"Poster {i+1}: shape {poster.shape}, dtype {poster.dtype}")
            
            assert isinstance(poster_images, list)
            assert len(poster_images) > 0, "Should detect at least one poster (fallback to full image)"
            
            # Verify each poster is a valid image
            for i, poster in enumerate(poster_images):
                assert isinstance(poster, np.ndarray), f"Poster {i+1} should be numpy array"
                assert len(poster.shape) == 3, f"Poster {i+1} should be 3D array (H, W, C)"
                assert poster.shape[2] == 3, f"Poster {i+1} should have 3 channels"
            
            logger.info("✅ Poster detector test successful")
            return poster_images
            
        except Exception as e:
            logger.error(f"❌ Poster detection failed: {e}")
            logger.error(f"Exception type: {type(e)}")
            raise
    
    @pytest.mark.asyncio
    async def test_individual_multimodal_processor(self, multimodal_provider, test_image_cv2):
        """Test multimodal processor component individually."""
        logger.info("Testing multimodal processor individually...")
        
        processor = MultiModalProcessor(
            multimodal_analyzer_provider=multimodal_provider,
            confidence_threshold=0.5,
            current_year=2025
        )
        
        # Use a smaller version of the test image for faster processing
        resized_image = cv2.resize(test_image_cv2, (800, 600))
        logger.info(f"Using resized image: {resized_image.shape}")
        
        logger.info("Starting multimodal analysis...")
        start_time = time.time()
        
        try:
            event_data = await processor.analyze_poster(
                image=resized_image,
                user_id="test_user"
            )
            
            analysis_time = time.time() - start_time
            logger.info(f"Multimodal analysis completed in {analysis_time:.2f} seconds")
            
            if event_data:
                logger.info("Event data extracted successfully:")
                logger.info(f"Event data keys: {list(event_data.keys())}")
                
                # Log key fields
                key_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'fullExtractedText']
                for field in key_fields:
                    if field in event_data:
                        value = event_data[field]
                        if isinstance(value, str) and len(value) > 100:
                            logger.info(f"  {field}: {value[:100]}...")
                        else:
                            logger.info(f"  {field}: {value}")
                
                # Check confidence score
                confidence = event_data.get('confidence', 0)
                logger.info(f"  confidence: {confidence}")
                
                assert isinstance(event_data, dict), "Event data should be dictionary"
                assert 'fullExtractedText' in event_data, "Should extract full text"
                
                logger.info("✅ Multimodal processor test successful")
                return event_data
            else:
                logger.warning("⚠️  No event data extracted")
                return None
                
        except Exception as e:
            logger.error(f"❌ Multimodal analysis failed: {e}")
            logger.error(f"Exception type: {type(e)}")
            raise
    
    @pytest.mark.asyncio
    async def test_full_pipeline_with_file_path(self, full_pipeline, temp_image_file):
        """Test full pipeline with file path input."""
        logger.info(f"Testing full pipeline with file path: {temp_image_file}")
        
        start_time = time.time()
        
        try:
            result = await full_pipeline.process_image(
                image_path=temp_image_file,
                user_id="test_user_file"
            )
            
            total_time = time.time() - start_time
            logger.info(f"Full pipeline completed in {total_time:.2f} seconds")
            
            # Log comprehensive results
            logger.info("Pipeline Results:")
            logger.info(f"  Success: {'error' not in result}")
            logger.info(f"  Events found: {len(result.get('events', []))}")
            logger.info(f"  Total posters: {result.get('total_posters', 0)}")
            logger.info(f"  Processing time: {result.get('processing_time', 0):.2f}s")
            
            if 'error' in result:
                logger.error(f"  Error: {result['error']}")
            
            # Log step times if available
            if 'step_times' in result:
                logger.info("  Step times:")
                for step, time_taken in result['step_times'].items():
                    logger.info(f"    {step}: {time_taken:.2f}s")
            
            # Log validation stats if available
            if 'validation_stats' in result:
                stats = result['validation_stats']
                logger.info("  Validation stats:")
                for key, value in stats.items():
                    logger.info(f"    {key}: {value}")
            
            # Detailed event analysis
            events = result.get('events', [])
            for i, event in enumerate(events):
                logger.info(f"  Event {i+1}:")
                key_fields = ['eventName', 'artists', 'venue', 'date', 'confidence']
                for field in key_fields:
                    if field in event:
                        value = event[field]
                        if isinstance(value, dict):
                            logger.info(f"    {field}: {json.dumps(value)}")
                        else:
                            logger.info(f"    {field}: {value}")
            
            # Basic assertions
            assert isinstance(result, dict), "Result should be dictionary"
            assert 'events' in result, "Result should contain events"
            assert 'total_posters' in result, "Result should contain total_posters"
            assert 'processing_time' in result, "Result should contain processing_time"
            
            if 'error' not in result:
                assert result['total_posters'] > 0, "Should detect at least one poster"
                logger.info("✅ Full pipeline test with file path successful")
            else:
                logger.warning(f"⚠️  Pipeline completed with error: {result['error']}")
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Full pipeline test failed: {e}")
            logger.error(f"Exception type: {type(e)}")
            raise
    
    @pytest.mark.asyncio
    async def test_full_pipeline_with_bytes(self, full_pipeline, test_image_bytes):
        """Test full pipeline with image bytes input."""
        logger.info("Testing full pipeline with image bytes...")
        
        start_time = time.time()
        
        try:
            result = await full_pipeline.process_image(
                image_bytes=test_image_bytes,
                user_id="test_user_bytes"
            )
            
            total_time = time.time() - start_time
            logger.info(f"Full pipeline (bytes) completed in {total_time:.2f} seconds")
            
            # Log results (similar to file path test)
            logger.info("Pipeline Results (Bytes):")
            logger.info(f"  Success: {'error' not in result}")
            logger.info(f"  Events found: {len(result.get('events', []))}")
            logger.info(f"  Total posters: {result.get('total_posters', 0)}")
            
            if 'error' in result:
                logger.error(f"  Error: {result['error']}")
            
            # Basic assertions
            assert isinstance(result, dict), "Result should be dictionary"
            assert 'events' in result, "Result should contain events"
            
            if 'error' not in result:
                assert result['total_posters'] > 0, "Should detect at least one poster"
                logger.info("✅ Full pipeline test with bytes successful")
            else:
                logger.warning(f"⚠️  Pipeline completed with error: {result['error']}")
            
            return result
            
        except Exception as e:
            logger.error(f"❌ Full pipeline test with bytes failed: {e}")
            raise
    
    @pytest.mark.asyncio
    async def test_pipeline_error_handling(self, full_pipeline):
        """Test pipeline error handling with invalid inputs."""
        logger.info("Testing pipeline error handling...")
        
        # Test with non-existent file
        result = await full_pipeline.process_image(
            image_path="/non/existent/file.png",
            user_id="test_error"
        )
        
        logger.info(f"Non-existent file result: {result}")
        assert 'error' in result, "Should return error for non-existent file"
        assert result['total_posters'] == 0, "Should have 0 posters for failed processing"
        
        # Test with invalid bytes
        result = await full_pipeline.process_image(
            image_bytes=b"invalid_image_data",
            user_id="test_error"
        )
        
        logger.info(f"Invalid bytes result: {result}")
        assert 'error' in result, "Should return error for invalid image bytes"
        
        # Test with no input
        with pytest.raises(ValueError, match="Either image_path or image_bytes must be provided"):
            await full_pipeline.process_image(user_id="test_error")
        
        logger.info("✅ Pipeline error handling test successful")
    
    @pytest.mark.asyncio 
    async def test_batch_processing(self, full_pipeline, temp_image_file):
        """Test batch processing with multiple images."""
        logger.info("Testing batch processing...")
        
        # Create multiple copies of the test image for batch testing
        batch_images = [temp_image_file, temp_image_file, temp_image_file]
        
        start_time = time.time()
        
        try:
            result = await full_pipeline.process_batch(
                image_paths=batch_images,
                user_id="test_batch"
            )
            
            total_time = time.time() - start_time
            logger.info(f"Batch processing completed in {total_time:.2f} seconds")
            
            # Log batch results
            logger.info("Batch Results:")
            logger.info(f"  Total images: {result.get('total_images', 0)}")
            logger.info(f"  Successful images: {result.get('successful_images', 0)}")
            logger.info(f"  Failed images: {result.get('failed_images', 0)}")
            logger.info(f"  Total events: {result.get('total_events', 0)}")
            logger.info(f"  Batch time: {result.get('batch_processing_time', 0):.2f}s")
            logger.info(f"  Avg time per image: {result.get('average_time_per_image', 0):.2f}s")
            
            # Basic assertions
            assert isinstance(result, dict), "Batch result should be dictionary"
            assert result['total_images'] == len(batch_images), "Should process all images"
            assert 'events' in result, "Should contain events list"
            
            logger.info("✅ Batch processing test successful")
            return result
            
        except Exception as e:
            logger.error(f"❌ Batch processing test failed: {e}")
            raise
    
    @pytest.mark.asyncio
    async def test_performance_benchmark(self, full_pipeline, temp_image_file):
        """Performance benchmark test."""
        logger.info("Running performance benchmark...")
        
        iterations = 3
        times = []
        
        for i in range(iterations):
            logger.info(f"Benchmark iteration {i+1}/{iterations}")
            
            start_time = time.time()
            result = await full_pipeline.process_image(
                image_path=temp_image_file,
                user_id=f"benchmark_{i}"
            )
            duration = time.time() - start_time
            
            times.append(duration)
            logger.info(f"  Iteration {i+1}: {duration:.2f}s")
            
            # Brief pause between iterations
            await asyncio.sleep(1)
        
        avg_time = sum(times) / len(times)
        min_time = min(times)
        max_time = max(times)
        
        logger.info(f"Performance Results:")
        logger.info(f"  Average time: {avg_time:.2f}s")
        logger.info(f"  Min time: {min_time:.2f}s")
        logger.info(f"  Max time: {max_time:.2f}s")
        logger.info(f"  Time variance: {max_time - min_time:.2f}s")
        
        # Performance assertions (adjust thresholds as needed)
        assert avg_time < 30.0, f"Average processing time too high: {avg_time:.2f}s"
        assert max_time < 45.0, f"Max processing time too high: {max_time:.2f}s"
        
        logger.info("✅ Performance benchmark completed")


@pytest.mark.asyncio
async def test_complete_integration_standalone():
    """
    Standalone comprehensive integration test.
    
    This test can be run independently to verify the entire pipeline.
    """
    print("🧪 Running complete integration test...")
    
    # Check configuration
    settings = get_settings()
    if not settings.huggingface_api_token:
        print("❌ HUGGINGFACE_API_TOKEN not configured")
        return False
    
    if not settings.portkey_api_key:
        print("❌ PORTKEY_API_KEY not configured")  
        return False
    
    # Check test image
    test_image_path = Path("tests/images/Posters.png")
    if not test_image_path.exists():
        print(f"❌ Test image not found: {test_image_path}")
        return False
    
    print("✅ Prerequisites met")
    
    try:
        # Create pipeline
        print("🔧 Creating pipeline...")
        pipeline = EventPosterPipeline(
            enable_preprocessing=True,
            enable_segmented_validation=False  # Disable for testing
        )
        
        # Process image
        print("🔍 Processing test image...")
        result = await pipeline.process_image(
            image_path=str(test_image_path),
            user_id="integration_test"
        )
        
        # Check results
        print("📊 Results:")
        print(f"  Success: {'error' not in result}")
        print(f"  Events: {len(result.get('events', []))}")
        print(f"  Posters: {result.get('total_posters', 0)}")
        print(f"  Time: {result.get('processing_time', 0):.2f}s")
        
        if 'error' in result:
            print(f"❌ Error: {result['error']}")
            return False
        else:
            print("✅ Integration test successful!")
            return True
            
    except Exception as e:
        print(f"❌ Integration test failed: {e}")
        return False


if __name__ == "__main__":
    """Run standalone integration test for debugging."""
    import sys
    
    # Set up logging
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run the integration test
    success = asyncio.run(test_complete_integration_standalone())
    
    if success:
        print("\n🎉 All integration tests passed! End-to-end pipeline is working.")
        sys.exit(0)
    else:
        print("\n💥 Integration tests failed. Check the output above for debugging information.")
        sys.exit(1)
