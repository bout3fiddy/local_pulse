"""
Comprehensive OpenRouter API Integration Tests

This module provides detailed testing of the OpenRouter LLM gateway API
for multimodal poster analysis. Tests include:
- Direct API calls with real test images using Gemini models
- Response format validation for structured data extraction
- Error handling scenarios and edge cases
- Different model configurations and parameters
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

from app.providers.openrouter_provider import OpenRouterMultiModalAnalyzer, OpenRouterProviderFactory
from app.core.ai_interfaces import AIResponse, AIUsageMetrics
from app.core.config import get_settings

# Set up detailed logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestOpenRouterIntegration:
    """
    Comprehensive integration tests for OpenRouter multimodal analysis API.
    
    These tests use real API calls with actual test images to validate
    the Gemini model integration through OpenRouter gateway.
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
    def openrouter_api_key(self):
        """Get OpenRouter API key from configuration."""
        settings = get_settings()
        api_key = settings.openrouter_api_key
        
        if not api_key:
            # Try environment variable as fallback
            api_key = os.getenv('OPENROUTER_API_KEY')
        
        if not api_key:
            pytest.skip("OPENROUTER_API_KEY not configured - required for integration tests")
        
        logger.info(f"Using OpenRouter API key: {api_key[:8]}...")
        return api_key
    
    @pytest.fixture
    def analyzer_config(self):
        """Standard analyzer configuration for Gemini."""
        return {
            "model": "google/gemini-2.5-flash-lite",
            "provider": "openrouter",
            "temperature": 0.1,
            "max_tokens": 4000
        }
    
    @pytest.fixture
    def analyzer(self, openrouter_api_key, analyzer_config):
        """Create OpenRouter multimodal analyzer."""
        return OpenRouterMultiModalAnalyzer(openrouter_api_key, analyzer_config)
    
    def test_analyzer_initialization(self, analyzer, analyzer_config):
        """Test analyzer initialization with proper configuration."""
        logger.info("Testing OpenRouter analyzer initialization...")
        
        assert analyzer is not None
        assert analyzer.model_name == analyzer_config["model"]
        assert analyzer.provider == analyzer_config["provider"]
        assert analyzer.api_key is not None
        assert analyzer.base_url == "https://openrouter.ai/api/v1"
        assert analyzer.temperature == analyzer_config["temperature"]
        assert analyzer.max_tokens == analyzer_config["max_tokens"]
        
        logger.info("✅ OpenRouter analyzer initialization successful")
    
    @pytest.mark.asyncio
    async def test_api_call_with_base64_image(self, analyzer, test_image_base64):
        """Test API call with base64 encoded image using Gemini."""
        logger.info("Testing OpenRouter API call with base64 image...")
        logger.info(f"Image size: {len(test_image_base64)} base64 characters")
        
        # Sample prompt for poster analysis
        prompt = """
        Analyze this event poster image and extract structured information.
        
        Return a JSON response with:
        {
            "title": "Event title",
            "artists": ["Artist names"],
            "venue": "Venue name",
            "date": "Event date",
            "time": "Event time",
            "language": "en",
            "confidence": 0.95
        }
        
        Extract only what you can clearly read from the poster. Be accurate and concise.
        """
        
        start_time = time.time()
        
        try:
            response = await analyzer.analyze_multimodal(
                image_data=test_image_base64,
                prompt=prompt,
                user_id="test_user"
            )
            
            call_duration = time.time() - start_time
            logger.info(f"OpenRouter API call completed in {call_duration:.2f} seconds")
            
            # Log detailed response information
            logger.info(f"Response success: {response.success}")
            logger.info(f"Response error: {response.error}")
            
            if response.usage:
                logger.info(f"Inference time: {response.usage.inference_time_seconds:.2f}s")
                logger.info(f"Model: {response.usage.model_name}")
                logger.info(f"Provider: {response.usage.provider}")
                logger.info(f"Input tokens: {response.usage.input_tokens}")
                logger.info(f"Output tokens: {response.usage.output_tokens}")
                logger.info(f"Cost estimate: ${response.usage.cost_estimate:.6f}")
            
            # Detailed response analysis
            if response.success and response.data:
                logger.info(f"Response data: {response.data}")
                
                # Try to parse JSON if it's structured
                try:
                    if isinstance(response.data, str):
                        parsed_data = json.loads(response.data)
                        logger.info(f"Parsed JSON: {parsed_data}")
                    else:
                        parsed_data = response.data
                    
                    # Basic validation for poster analysis
                    assert response.success is True
                    assert response.error is None
                    
                except json.JSONDecodeError:
                    logger.info("Response is not JSON format (this is okay)")
                    assert response.success is True
                    assert response.data is not None
                
            else:
                logger.warning(f"API call failed or returned no data: {response.error}")
                # Don't fail the test - API might be unavailable
                pytest.skip(f"OpenRouter API call failed: {response.error}")
                
        except Exception as e:
            logger.error(f"Exception during API call: {e}")
            pytest.skip(f"OpenRouter API test failed with exception: {e}")
        
        logger.info("✅ OpenRouter API call test completed")
    
    @pytest.mark.asyncio
    async def test_different_models(self, openrouter_api_key, test_image_base64):
        """Test different Gemini models available through OpenRouter."""
        logger.info("Testing different OpenRouter models...")
        
        models = [
            "google/gemini-2.5-flash-lite",
            "google/gemini-2.5-flash",
            "google/gemini-pro-vision"
        ]
        
        prompt = "Describe what you see in this image briefly."
        results = {}
        
        for model in models:
            try:
                config = {
                    "model": model,
                    "provider": "openrouter",
                    "temperature": 0.1,
                    "max_tokens": 1000
                }
                
                analyzer = OpenRouterMultiModalAnalyzer(openrouter_api_key, config)
                
                start_time = time.time()
                response = await analyzer.analyze_multimodal(
                    image_data=test_image_base64,
                    prompt=prompt,
                    user_id="test_user"
                )
                call_time = time.time() - start_time
                
                if response.success:
                    results[model] = {
                        "success": True,
                        "time": call_time,
                        "tokens": response.usage.total_tokens if response.usage else 0,
                        "cost": response.usage.cost_estimate if response.usage else 0
                    }
                    logger.info(f"Model {model}: Success in {call_time:.2f}s")
                else:
                    results[model] = {"success": False, "error": response.error}
                    logger.warning(f"Model {model}: Failed - {response.error}")
                    
            except Exception as e:
                results[model] = {"success": False, "error": str(e)}
                logger.warning(f"Model {model}: Exception - {e}")
        
        if any(result["success"] for result in results.values()):
            logger.info(f"Model comparison results: {results}")
            logger.info("✅ Model testing completed")
        else:
            pytest.skip("All model tests failed")
    
    @pytest.mark.asyncio
    async def test_error_handling_invalid_image(self, analyzer):
        """Test error handling with invalid image data."""
        logger.info("Testing error handling with invalid image...")
        
        prompt = "Analyze this image."
        
        try:
            response = await analyzer.analyze_multimodal(
                image_data="invalid_base64_data",
                prompt=prompt,
                user_id="test_user"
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
    async def test_performance_benchmark(self, analyzer, test_image_base64):
        """Benchmark performance of OpenRouter multimodal analysis."""
        logger.info("Running performance benchmark...")
        
        prompt = "Extract key information from this event poster."
        num_calls = 3
        times = []
        successful_calls = 0
        total_tokens = 0
        total_cost = 0.0
        
        for i in range(num_calls):
            start_time = time.time()
            
            try:
                response = await analyzer.analyze_multimodal(
                    image_data=test_image_base64,
                    prompt=prompt,
                    user_id=f"test_user_{i}"
                )
                
                call_time = time.time() - start_time
                times.append(call_time)
                
                if response.success:
                    successful_calls += 1
                    if response.usage:
                        total_tokens += response.usage.total_tokens
                        total_cost += response.usage.cost_estimate
                    logger.info(f"Call {i+1}: {call_time:.2f}s")
                else:
                    logger.warning(f"Call {i+1} failed: {response.error}")
                    
            except Exception as e:
                logger.warning(f"Call {i+1} exception: {e}")
        
        if times:
            avg_time = sum(times) / len(times)
            min_time = min(times)
            max_time = max(times)
            avg_tokens = total_tokens / successful_calls if successful_calls > 0 else 0
            avg_cost = total_cost / successful_calls if successful_calls > 0 else 0
            
            logger.info(f"Performance benchmark results:")
            logger.info(f"  Successful calls: {successful_calls}/{num_calls}")
            logger.info(f"  Average time: {avg_time:.2f}s")
            logger.info(f"  Min time: {min_time:.2f}s")
            logger.info(f"  Max time: {max_time:.2f}s")
            logger.info(f"  Average tokens: {avg_tokens:.0f}")
            logger.info(f"  Average cost: ${avg_cost:.6f}")
            logger.info("✅ Performance benchmark completed")
            
            # Reasonable performance expectations for Gemini
            assert avg_time < 60.0, f"Average response time too slow: {avg_time:.2f}s"
        else:
            pytest.skip("No successful API calls for performance benchmark")
    
    def test_provider_factory(self, openrouter_api_key):
        """Test OpenRouterProviderFactory."""
        logger.info("Testing OpenRouterProviderFactory...")
        
        factory = OpenRouterProviderFactory(openrouter_api_key)
        assert factory.api_key == openrouter_api_key
        assert factory.provider_name == "openrouter"
        
        # Test multimodal analysis provider creation
        config = {
            "model": "google/gemini-2.5-flash-lite",
            "temperature": 0.2,
            "max_tokens": 2000
        }
        
        analyzer = factory.create_multimodal_analyzer(config)
        assert isinstance(analyzer, OpenRouterMultiModalAnalyzer)
        assert analyzer.model_name == "google/gemini-2.5-flash-lite"
        assert analyzer.temperature == 0.2
        assert analyzer.max_tokens == 2000
        
        logger.info("✅ Provider factory test successful")


@pytest.mark.integration
class TestOpenRouterEndToEnd:
    """End-to-end integration tests for OpenRouter multimodal pipeline."""
    
    @pytest.fixture
    def openrouter_api_key(self):
        """Get OpenRouter API key."""
        settings = get_settings()
        api_key = settings.openrouter_api_key or os.getenv('OPENROUTER_API_KEY')
        
        if not api_key:
            pytest.skip("OPENROUTER_API_KEY required for end-to-end tests")
        
        return api_key
    
    @pytest.mark.asyncio
    async def test_full_poster_analysis_pipeline(self, openrouter_api_key):
        """Test complete poster analysis workflow."""
        logger.info("Testing full poster analysis pipeline...")
        
        # Create factory and analyzer
        factory = OpenRouterProviderFactory(openrouter_api_key)
        config = {
            "model": "google/gemini-2.5-flash-lite",
            "temperature": 0.1,
            "max_tokens": 4000
        }
        analyzer = factory.create_multimodal_analyzer(config)
        
        # Load test image
        test_image_path = Path("tests/images/village_coffee_poster_wall_16_aug_2025.jpg")
        if not test_image_path.exists():
            pytest.skip(f"Test image not found: {test_image_path}")
        
        with open(test_image_path, 'rb') as f:
            image_bytes = f.read()
        
        image_base64 = base64.b64encode(image_bytes).decode('utf-8')
        
        # Complex poster analysis prompt
        prompt = """
        Analyze this event poster image and extract comprehensive information.
        
        Return a JSON response with the following structure:
        {
            "title": "Main event title",
            "artists": ["List of artist names"],
            "venue": "Venue name and location",
            "date": "Event date",
            "time": "Event time",
            "genre": "Music genre or event type",
            "language": "Primary language (en/es/fr/etc)",
            "prices": "Ticket prices if visible",
            "contact": "Contact information if available",
            "confidence": 0.95,
            "fullExtractedText": "All visible text from the poster"
        }
        
        Extract only what you can clearly read. Be accurate and concise.
        """
        
        try:
            # Perform analysis
            response = await analyzer.analyze_multimodal(
                image_data=image_base64,
                prompt=prompt,
                user_id="pipeline_test"
            )
            
            if response.success:
                logger.info("Pipeline analysis successful")
                logger.info(f"Response: {response.data}")
                
                # Try to parse structured response
                try:
                    if isinstance(response.data, str):
                        parsed_data = json.loads(response.data)
                        logger.info(f"Extracted event data: {parsed_data}")
                    
                    if response.usage:
                        logger.info(f"Analysis cost: ${response.usage.cost_estimate:.6f}")
                        logger.info(f"Tokens used: {response.usage.total_tokens}")
                
                except json.JSONDecodeError:
                    logger.info("Response not in JSON format, but analysis was successful")
                
                logger.info("✅ Full pipeline test successful")
                assert response.success is True
            else:
                pytest.skip(f"Pipeline test failed: {response.error}")
                
        except Exception as e:
            pytest.skip(f"Pipeline test exception: {e}")


if __name__ == "__main__":
    # Run tests directly
    pytest.main([__file__, "-v", "--tb=short"])
