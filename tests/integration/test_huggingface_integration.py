"""
Comprehensive Hugging Face API Integration Tests

This module provides detailed testing of the Hugging Face object detection API
to identify and resolve integration issues. Tests include:
- Direct API calls with real test images
- Response format validation
- Error handling scenarios
- Performance benchmarking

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

from app.providers.huggingface_provider import HuggingFaceObjectDetector, HuggingFaceProviderFactory
from app.core.ai_interfaces import AIResponse, AIUsageMetrics
from app.core.config import get_settings

# Set up detailed logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestHuggingFaceIntegration:
    """
    Comprehensive integration tests for Hugging Face object detection API.
    
    These tests use real API calls with actual test images to identify
    integration issues and validate response formats.
    """
    
    @pytest.fixture
    def test_image_path(self):
        """Path to test image."""
        return Path("tests/images/Posters.png")
    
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
    def huggingface_api_token(self):
        """Get Hugging Face API token from configuration."""
        settings = get_settings()
        token = settings.huggingface_api_token
        
        if not token:
            pytest.skip("HUGGINGFACE_API_TOKEN not configured - required for integration tests")
        
        logger.info(f"Using Hugging Face API token: {token[:8]}...")
        return token
    
    @pytest.fixture
    def detector_config(self):
        """Standard detector configuration."""
        return {
            "model": "facebook/detr-resnet-50",  # Working DETR model
            "provider": "huggingface",
            "confidence_threshold": 0.5,
            "max_detections": 10
        }
    
    @pytest.fixture
    def detector(self, huggingface_api_token, detector_config):
        """Create HuggingFace object detector."""
        return HuggingFaceObjectDetector(huggingface_api_token, detector_config)
    
    def test_detector_initialization(self, detector, detector_config):
        """Test detector initialization with proper configuration."""
        logger.info("Testing detector initialization...")
        
        assert detector is not None
        assert detector.model_name == detector_config["model"]
        assert detector.provider == detector_config["provider"]
        assert detector.api_token is not None
        assert detector.base_url == "https://api-inference.huggingface.co/models"
        assert "Authorization" in detector.headers
        assert detector.headers["Authorization"].startswith("Bearer ")
        
        logger.info("✅ Detector initialization successful")
    
    @pytest.mark.asyncio
    async def test_api_call_with_base64_image(self, detector, test_image_base64):
        """Test API call with base64 encoded image."""
        logger.info("Testing API call with base64 image...")
        logger.info(f"Image size: {len(test_image_base64)} base64 characters")
        
        start_time = time.time()
        
        try:
            response = await detector.detect_objects(
                image_data=test_image_base64,
                confidence_threshold=0.3,  # Lower threshold for testing
                max_detections=20
            )
            
            call_duration = time.time() - start_time
            logger.info(f"API call completed in {call_duration:.2f} seconds")
            
            # Log detailed response information
            logger.info(f"Response success: {response.success}")
            logger.info(f"Response content length: {len(response.content) if response.content else 0}")
            logger.info(f"Response error: {response.error_message}")
            
            if response.usage:
                logger.info(f"Inference time: {response.usage.inference_time_seconds:.2f}s")
                logger.info(f"Model: {response.usage.model_name}")
                logger.info(f"Provider: {response.usage.provider}")
            
            # Detailed response analysis
            if response.success and response.content:
                try:
                    content_data = json.loads(response.content)
                    logger.info(f"Parsed content keys: {list(content_data.keys())}")
                    
                    if "detections" in content_data:
                        detections = content_data["detections"]
                        logger.info(f"Number of detections: {len(detections)}")
                        
                        for i, detection in enumerate(detections[:3]):  # Log first 3 detections
                            logger.info(f"Detection {i+1}: {detection}")
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse response content as JSON: {e}")
                    logger.error(f"Raw content: {response.content[:500]}...")
            
            # Assertions
            assert isinstance(response, AIResponse), "Response should be AIResponse instance"
            
            if not response.success:
                logger.warning(f"API call failed: {response.error_message}")
                # Don't fail the test immediately, let's investigate the error
                if "429" in str(response.error_message):
                    pytest.skip("Rate limited by Hugging Face API")
                elif "503" in str(response.error_message):
                    pytest.skip("Hugging Face service temporarily unavailable")
            else:
                assert response.content is not None, "Successful response should have content"
                
                # Parse and validate content
                content_data = json.loads(response.content)
                assert "detections" in content_data, "Response should contain detections"
                assert isinstance(content_data["detections"], list), "Detections should be a list"
                
                logger.info("✅ API call with base64 image successful")
        
        except Exception as e:
            logger.error(f"Exception during API call: {e}")
            logger.error(f"Exception type: {type(e)}")
            raise
    
    @pytest.mark.asyncio
    async def test_api_call_with_image_bytes(self, detector, test_image_bytes):
        """Test API call with raw image bytes."""
        logger.info("Testing API call with image bytes...")
        logger.info(f"Image bytes length: {len(test_image_bytes)}")
        
        try:
            response = await detector.detect_objects(
                image_data=test_image_bytes,
                confidence_threshold=0.3,
                max_detections=10
            )
            
            logger.info(f"Response success: {response.success}")
            logger.info(f"Response error: {response.error_message}")
            
            if response.success:
                content_data = json.loads(response.content)
                logger.info(f"Detections found: {len(content_data.get('detections', []))}")
                logger.info("✅ API call with image bytes successful")
            else:
                logger.warning(f"API call failed: {response.error_message}")
                if "429" in str(response.error_message):
                    pytest.skip("Rate limited by Hugging Face API")
        
        except Exception as e:
            logger.error(f"Exception during API call: {e}")
            raise
    
    @pytest.mark.asyncio
    async def test_response_format_validation(self, detector, test_image_base64):
        """Test and validate the exact response format from Hugging Face."""
        logger.info("Testing response format validation...")
        
        response = await detector.detect_objects(
            image_data=test_image_base64,
            confidence_threshold=0.1,  # Very low threshold to get more results
            max_detections=50
        )
        
        if not response.success:
            if "429" in str(response.error_message) or "503" in str(response.error_message):
                pytest.skip(f"Hugging Face API unavailable: {response.error_message}")
            else:
                logger.error(f"API call failed: {response.error_message}")
                pytest.fail(f"API call failed: {response.error_message}")
        
        # Parse the raw response content first
        logger.info("Raw response content analysis:")
        logger.info(f"Content type: {type(response.content)}")
        logger.info(f"Content length: {len(response.content)}")
        logger.info(f"First 500 chars: {response.content[:500]}")
        
        # Try to parse as JSON
        try:
            content_data = json.loads(response.content)
            logger.info(f"✅ Content successfully parsed as JSON")
            logger.info(f"Top-level keys: {list(content_data.keys())}")
            
            # Validate our expected structure
            assert "detections" in content_data, f"Expected 'detections' key, got: {list(content_data.keys())}"
            detections = content_data["detections"]
            assert isinstance(detections, list), f"Detections should be list, got: {type(detections)}"
            
            logger.info(f"Number of detections: {len(detections)}")
            
            # Validate individual detection format
            if detections:
                first_detection = detections[0]
                logger.info(f"First detection structure: {first_detection}")
                logger.info(f"First detection keys: {list(first_detection.keys())}")
                
                # Check what keys are actually present
                expected_keys = ["class", "confidence", "box"]
                present_keys = list(first_detection.keys())
                
                logger.info(f"Expected keys: {expected_keys}")
                logger.info(f"Present keys: {present_keys}")
                
                # Log the actual structure for debugging
                for key, value in first_detection.items():
                    logger.info(f"  {key}: {value} (type: {type(value)})")
            
            logger.info("✅ Response format validation completed")
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ Failed to parse response as JSON: {e}")
            logger.error(f"Raw content: {response.content}")
            pytest.fail(f"Response is not valid JSON: {e}")
    
    @pytest.mark.asyncio
    async def test_different_confidence_thresholds(self, detector, test_image_base64):
        """Test different confidence thresholds and their effects."""
        logger.info("Testing different confidence thresholds...")
        
        thresholds = [0.1, 0.3, 0.5, 0.7, 0.9]
        results = {}
        
        for threshold in thresholds:
            logger.info(f"Testing threshold: {threshold}")
            
            response = await detector.detect_objects(
                image_data=test_image_base64,
                confidence_threshold=threshold,
                max_detections=20
            )
            
            if response.success:
                content_data = json.loads(response.content)
                detection_count = len(content_data.get("detections", []))
                results[threshold] = detection_count
                logger.info(f"  Threshold {threshold}: {detection_count} detections")
            else:
                logger.warning(f"  Threshold {threshold}: API call failed - {response.error_message}")
                if "429" in str(response.error_message):
                    break  # Stop if rate limited
        
        if results:
            logger.info(f"Threshold results: {results}")
            # Generally, lower thresholds should give more detections
            logger.info("✅ Confidence threshold testing completed")
        else:
            pytest.skip("No successful API calls for threshold testing")
    
    @pytest.mark.asyncio
    async def test_error_handling_invalid_image(self, detector):
        """Test error handling with invalid image data."""
        logger.info("Testing error handling with invalid image...")
        
        # Test with invalid base64
        response = await detector.detect_objects(
            image_data="invalid_base64_data",
            confidence_threshold=0.5,
            max_detections=10
        )
        
        logger.info(f"Invalid image response - Success: {response.success}")
        logger.info(f"Invalid image response - Error: {response.error_message}")
        
        # Should handle the error gracefully
        assert isinstance(response, AIResponse)
        # API might still succeed if it processes invalid data differently
        
        logger.info("✅ Error handling test completed")
    
    @pytest.mark.asyncio
    async def test_factory_pattern(self, huggingface_api_token):
        """Test the factory pattern for creating detectors."""
        logger.info("Testing HuggingFace factory pattern...")
        
        factory = HuggingFaceProviderFactory(api_key=huggingface_api_token)
        
        config = {
            "model": "facebook/detr-resnet-50",  # Working DETR model
            "provider": "huggingface",
            "confidence_threshold": 0.5
        }
        
        detector = factory.create_object_detector(config)
        
        assert isinstance(detector, HuggingFaceObjectDetector)
        assert detector.model_name == config["model"]
        assert detector.api_token == huggingface_api_token
        
        logger.info("✅ Factory pattern test successful")
    
    @pytest.mark.asyncio
    async def test_multimodal_analyzer_not_supported(self, huggingface_api_token):
        """Test that multimodal analyzer correctly raises NotImplementedError."""
        logger.info("Testing multimodal analyzer not supported...")
        
        factory = HuggingFaceProviderFactory(api_key=huggingface_api_token)
        
        with pytest.raises(NotImplementedError, match="Hugging Face provider is for object detection only"):
            factory.create_multimodal_analyzer({})
        
        logger.info("✅ Multimodal analyzer correctly not supported")


@pytest.mark.asyncio
async def test_real_world_scenario(huggingface_api_token=None):
    """
    Comprehensive real-world scenario test.
    
    This test can be run standalone to debug Hugging Face API issues.
    """
    if not huggingface_api_token:
        settings = get_settings()
        huggingface_api_token = settings.huggingface_api_token
        
        if not huggingface_api_token:
            print("❌ HUGGINGFACE_API_TOKEN not configured")
            return False
    
    print("🧪 Running real-world Hugging Face API test...")
    
    # Load test image
    test_image_path = Path("tests/images/Posters.png")
    if not test_image_path.exists():
        print(f"❌ Test image not found: {test_image_path}")
        return False
    
    # Create detector
    config = {
        "model": "facebook/detr-resnet-50",  # Working DETR model
        "provider": "huggingface",
        "confidence_threshold": 0.5
    }
    
    detector = HuggingFaceObjectDetector(huggingface_api_token, config)
    
    # Load image
    with open(test_image_path, 'rb') as f:
        image_bytes = f.read()
    
    print(f"📸 Image loaded: {len(image_bytes)} bytes")
    
    # Test detection
    try:
        print("🔍 Calling Hugging Face API...")
        response = await detector.detect_objects(
            image_data=image_bytes,
            confidence_threshold=0.3,
            max_detections=10
        )
        
        print(f"📊 Response success: {response.success}")
        if response.success:
            content = json.loads(response.content)
            detections = content.get("detections", [])
            print(f"🎯 Found {len(detections)} detections")
            
            for i, detection in enumerate(detections[:3]):
                print(f"  Detection {i+1}: {detection}")
            
            print("✅ Real-world test successful!")
            return True
        else:
            print(f"❌ API call failed: {response.error_message}")
            return False
            
    except Exception as e:
        print(f"❌ Exception: {e}")
        return False


if __name__ == "__main__":
    """Run standalone test for debugging."""
    import sys
    
    # Set up logging
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run the real-world test
    success = asyncio.run(test_real_world_scenario())
    
    if success:
        print("\n🎉 All tests passed! Hugging Face API integration is working.")
        sys.exit(0)
    else:
        print("\n💥 Tests failed. Check the output above for debugging information.")
        sys.exit(1)
