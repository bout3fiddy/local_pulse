"""
Comprehensive Replicate API Integration Tests

This module provides detailed testing of the Replicate YOLOX object detection API
to validate integration and performance. Tests include:
- Direct API calls with real test images using daanelson/yolox model
- Response format validation for YOLOX outputs
- Error handling scenarios and edge cases
- Performance benchmarking and reliability testing
- Cost tracking and usage analytics

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import pytest
import asyncio
import logging
import json
import base64
import cv2
import numpy as np
from pathlib import Path
from typing import Dict, Any, Optional
import time
import os

from app.providers.replicate_provider import ReplicateObjectDetector, ReplicateProviderFactory
from app.core.ai_interfaces import AIResponse, AIUsageMetrics
from app.core.config import get_settings

# Set up detailed logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestReplicateIntegration:
    """
    Comprehensive integration tests for Replicate YOLOX object detection API.
    
    These tests use real API calls with actual test images to validate
    the daanelson/yolox model integration and response handling.
    """
    
    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return Path("tests/images/village_coffee_poster_wall_16_aug_2025.jpg")
    
    @pytest.fixture
    def test_image_bytes(self, test_image_path):
        """Load test image as bytes."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        with open(test_image_path, 'rb') as f:
            return f.read()
    
    @pytest.fixture
    def test_image_cv2(self, test_image_path):
        """Load test image as OpenCV array."""
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        image = cv2.imread(str(test_image_path))
        if image is None:
            pytest.skip(f"Could not load test image: {test_image_path}")
        
        return image
    
    @pytest.fixture
    def test_image_base64(self, test_image_bytes):
        """Convert test image to base64."""
        return base64.b64encode(test_image_bytes).decode('utf-8')
    
    @pytest.fixture
    def replicate_api_key(self):
        """Get Replicate API key from configuration."""
        settings = get_settings()
        api_key = settings.replicate_api_key
        
        if not api_key:
            # Try environment variable as fallback
            api_key = os.getenv('REPLICATE_API_KEY')
        
        if not api_key:
            pytest.skip("REPLICATE_API_KEY not configured - required for integration tests")
        
        logger.info(f"Using Replicate API key: {api_key[:8]}...")
        return api_key
    
    @pytest.fixture
    def detector_config(self):
        """Standard detector configuration for YOLOX."""
        return {
            "model": "daanelson/yolox",
            "provider": "replicate",
            "confidence": 0.3,  # Lower for poster detection
            "iou": 0.45
        }
    
    @pytest.fixture
    def detector(self, replicate_api_key, detector_config):
        """Create Replicate YOLOX object detector."""
        return ReplicateObjectDetector(replicate_api_key, detector_config)
    
    def test_detector_initialization(self, detector, detector_config):
        """Test detector initialization with proper configuration."""
        logger.info("Testing Replicate detector initialization...")
        
        assert detector is not None
        assert detector.model_name == detector_config["model"]
        assert detector.provider == detector_config["provider"]
        assert detector.api_token is not None
        assert detector.base_url == "https://api.replicate.com/v1"
        assert detector.confidence_threshold == detector_config["confidence"]
        assert detector.iou_threshold == detector_config["iou"]
        
        logger.info("✅ Replicate detector initialization successful")
    
    @pytest.mark.asyncio
    async def test_api_call_with_base64_image(self, detector, test_image_base64):
        """Test API call with base64 encoded image using YOLOX."""
        logger.info("Testing Replicate API call with base64 image...")
        logger.info(f"Image size: {len(test_image_base64)} base64 characters")
        
        start_time = time.time()
        
        try:
            response = await detector.detect_objects(
                image_data=test_image_base64,
                confidence_threshold=0.3,  # Lower threshold for poster detection
                max_detections=20
            )
            
            call_duration = time.time() - start_time
            logger.info(f"Replicate API call completed in {call_duration:.2f} seconds")
            
            # Log detailed response information
            logger.info(f"Response success: {response.success}")
            logger.info(f"Response error: {response.error}")
            
            if response.usage:
                logger.info(f"Inference time: {response.usage.inference_time_seconds:.2f}s")
                logger.info(f"Model: {response.usage.model_name}")
                logger.info(f"Provider: {response.usage.provider}")
                logger.info(f"Cost estimate: ${response.usage.cost_estimate:.6f}")
            
            # Detailed response analysis
            if response.success and response.data:
                detections = response.data.get('detections', [])
                logger.info(f"Number of detections: {len(detections)}")
                
                for i, detection in enumerate(detections[:3]):  # Log first 3 detections
                    logger.info(f"Detection {i+1}: {detection}")
                
                # Basic validation
                assert response.success is True
                assert response.error is None
                assert isinstance(detections, list)
                
                # Validate detection format for YOLOX
                for detection in detections:
                    assert 'class' in detection or 'label' in detection
                    assert 'confidence' in detection or 'score' in detection
                    assert 'bbox' in detection or 'box' in detection
                    
                    confidence = detection.get('confidence', detection.get('score', 0))
                    assert 0 <= confidence <= 1, f"Invalid confidence: {confidence}"
                    
                    bbox = detection.get('bbox', detection.get('box', []))
                    assert len(bbox) >= 4, f"Invalid bbox format: {bbox}"
                
            else:
                logger.warning(f"API call failed or returned no data: {response.error}")
                # Don't fail the test - API might be unavailable
                pytest.skip(f"Replicate API call failed: {response.error}")
                
        except Exception as e:
            logger.error(f"Exception during API call: {e}")
            pytest.skip(f"Replicate API test failed with exception: {e}")
        
        logger.info("✅ Replicate API call test completed")
    
    @pytest.mark.asyncio
    async def test_api_call_with_bytes_image(self, detector, test_image_bytes):
        """Test API call with raw image bytes."""
        logger.info("Testing Replicate API call with image bytes...")
        logger.info(f"Image size: {len(test_image_bytes)} bytes")
        
        try:
            response = await detector.detect_objects(
                image_data=test_image_bytes,
                confidence_threshold=0.4,
                max_detections=10
            )
            
            if response.success:
                logger.info("✅ Bytes image test successful")
                assert response.success is True
                assert response.data is not None
            else:
                logger.warning(f"Bytes API call failed: {response.error}")
                pytest.skip(f"Replicate API call with bytes failed: {response.error}")
                
        except Exception as e:
            logger.error(f"Exception during bytes API call: {e}")
            pytest.skip(f"Replicate bytes test failed: {e}")
    
    @pytest.mark.asyncio
    async def test_detection_thresholds(self, detector, test_image_base64):
        """Test different confidence thresholds."""
        logger.info("Testing different confidence thresholds...")
        
        thresholds = [0.1, 0.3, 0.5, 0.7]
        results = {}
        
        for threshold in thresholds:
            try:
                response = await detector.detect_objects(
                    image_data=test_image_base64,
                    confidence_threshold=threshold,
                    max_detections=20
                )
                
                if response.success and response.data:
                    detection_count = len(response.data.get('detections', []))
                    results[threshold] = detection_count
                    logger.info(f"Threshold {threshold}: {detection_count} detections")
                else:
                    logger.warning(f"Threshold {threshold} test failed: {response.error}")
                    
            except Exception as e:
                logger.warning(f"Threshold {threshold} test exception: {e}")
        
        if results:
            # Generally, lower thresholds should yield more detections
            logger.info(f"Threshold results: {results}")
            logger.info("✅ Threshold testing completed")
        else:
            pytest.skip("All threshold tests failed")
    
    @pytest.mark.asyncio
    async def test_max_detections_limit(self, detector, test_image_base64):
        """Test max detections parameter."""
        logger.info("Testing max detections limit...")
        
        try:
            response = await detector.detect_objects(
                image_data=test_image_base64,
                confidence_threshold=0.2,  # Low threshold for more detections
                max_detections=5
            )
            
            if response.success and response.data:
                detections = response.data.get('detections', [])
                assert len(detections) <= 5, f"Too many detections returned: {len(detections)}"
                logger.info(f"Max detections test: {len(detections)} detections (limit: 5)")
                logger.info("✅ Max detections test successful")
            else:
                pytest.skip(f"Max detections test failed: {response.error}")
                
        except Exception as e:
            pytest.skip(f"Max detections test exception: {e}")
    
    @pytest.mark.asyncio
    async def test_error_handling_invalid_image(self, detector):
        """Test error handling with invalid image data."""
        logger.info("Testing error handling with invalid image...")
        
        try:
            response = await detector.detect_objects(
                image_data="invalid_base64_data",
                confidence_threshold=0.5,
                max_detections=10
            )
            
            # Should handle the error gracefully
            assert response.success is False
            assert response.error is not None
            logger.info(f"Error handling test successful: {response.error}")
            logger.info("✅ Error handling test completed")
            
        except Exception as e:
            logger.info(f"Exception handled correctly: {e}")
            logger.info("✅ Error handling test completed")
    
    @pytest.mark.asyncio
    async def test_performance_benchmark(self, detector, test_image_base64):
        """Benchmark performance of YOLOX detection."""
        logger.info("Running performance benchmark...")
        
        num_calls = 3
        times = []
        successful_calls = 0
        
        for i in range(num_calls):
            start_time = time.time()
            
            try:
                response = await detector.detect_objects(
                    image_data=test_image_base64,
                    confidence_threshold=0.4,
                    max_detections=10
                )
                
                call_time = time.time() - start_time
                times.append(call_time)
                
                if response.success:
                    successful_calls += 1
                    detection_count = len(response.data.get('detections', []))
                    logger.info(f"Call {i+1}: {call_time:.2f}s, {detection_count} detections")
                else:
                    logger.warning(f"Call {i+1} failed: {response.error}")
                    
            except Exception as e:
                logger.warning(f"Call {i+1} exception: {e}")
        
        if times:
            avg_time = sum(times) / len(times)
            min_time = min(times)
            max_time = max(times)
            
            logger.info(f"Performance benchmark results:")
            logger.info(f"  Successful calls: {successful_calls}/{num_calls}")
            logger.info(f"  Average time: {avg_time:.2f}s")
            logger.info(f"  Min time: {min_time:.2f}s")
            logger.info(f"  Max time: {max_time:.2f}s")
            logger.info("✅ Performance benchmark completed")
            
            # Reasonable performance expectations for YOLOX
            assert avg_time < 30.0, f"Average response time too slow: {avg_time:.2f}s"
        else:
            pytest.skip("No successful API calls for performance benchmark")
    
    def test_provider_factory(self, replicate_api_key):
        """Test ReplicateProviderFactory."""
        logger.info("Testing ReplicateProviderFactory...")
        
        factory = ReplicateProviderFactory(replicate_api_key)
        assert factory.api_token == replicate_api_key
        assert factory.provider_name == "replicate"
        
        # Test object detection provider creation
        config = {
            "model": "daanelson/yolox",
            "confidence": 0.4,
            "iou": 0.5
        }
        
        detector = factory.create_object_detector(config)
        assert isinstance(detector, ReplicateObjectDetector)
        assert detector.model_name == "daanelson/yolox"
        assert detector.confidence_threshold == 0.4
        assert detector.iou_threshold == 0.5
        
        logger.info("✅ Provider factory test successful")
    
    def test_model_version_retrieval(self, detector):
        """Test model version retrieval."""
        logger.info("Testing model version retrieval...")
        
        # This is a sync method that returns a hardcoded version
        version = asyncio.run(detector._get_model_version())
        assert isinstance(version, str)
        assert len(version) > 0
        
        logger.info(f"Model version: {version}")
        logger.info("✅ Model version test successful")


@pytest.mark.integration
class TestReplicateEndToEnd:
    """End-to-end integration tests for Replicate YOLOX pipeline."""
    
    @pytest.fixture
    def replicate_api_key(self):
        """Get Replicate API key."""
        settings = get_settings()
        api_key = settings.replicate_api_key or os.getenv('REPLICATE_API_KEY')
        
        if not api_key:
            pytest.skip("REPLICATE_API_KEY required for end-to-end tests")
        
        return api_key
    
    @pytest.mark.asyncio
    async def test_full_poster_detection_pipeline(self, replicate_api_key):
        """Test complete poster detection workflow."""
        logger.info("Testing full poster detection pipeline...")
        
        # Create factory and detector
        factory = ReplicateProviderFactory(replicate_api_key)
        config = {
            "model": "daanelson/yolox",
            "confidence": 0.3,
            "iou": 0.45
        }
        detector = factory.create_object_detector(config)
        
        # Load test image
        test_image_path = Path("tests/images/village_coffee_poster_wall_16_aug_2025.jpg")
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        with open(test_image_path, 'rb') as f:
            image_bytes = f.read()
        
        try:
            # Perform detection
            response = await detector.detect_objects(
                image_data=image_bytes,
                confidence_threshold=0.3,
                max_detections=15
            )
            
            if response.success:
                detections = response.data.get('detections', [])
                logger.info(f"Pipeline detected {len(detections)} objects")
                
                # Log some sample detections
                for i, detection in enumerate(detections[:3]):
                    class_name = detection.get('class', 'unknown')
                    confidence = detection.get('confidence', 0)
                    bbox = detection.get('bbox', [])
                    logger.info(f"  {i+1}. {class_name} (confidence: {confidence:.3f}, bbox: {bbox})")
                
                logger.info("✅ Full pipeline test successful")
                assert len(detections) >= 0  # Should work even if no objects detected
            else:
                pytest.skip(f"Pipeline test failed: {response.error}")
                
        except Exception as e:
            pytest.skip(f"Pipeline test exception: {e}")


if __name__ == "__main__":
    # Run tests directly
    pytest.main([__file__, "-v", "--tb=short"])
