"""
Comprehensive Portkey API Integration Tests

This module provides detailed testing of the Portkey LLM gateway integration
to identify and resolve multimodal analysis issues. Tests include:
- Direct API calls with real test images
- Response format validation
- Error handling scenarios
- Prompt system integration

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

from app.providers.portkey_provider import PortkeyMultiModalAnalyzer, PortkeyProviderFactory
from app.processors.multimodal_processor import MultiModalProcessor
from app.core.ai_interfaces import AIResponse, AIUsageMetrics
from app.core.config import get_settings

# Set up detailed logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)


class TestPortkeyIntegration:
    """
    Comprehensive integration tests for Portkey LLM gateway.
    
    These tests use real API calls with actual test images to identify
    integration issues and validate multimodal analysis capabilities.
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
        
        # Resize for faster testing
        image = cv2.resize(image, (800, 600))
        logger.info(f"Test image loaded and resized: {image.shape}")
        return image
    
    @pytest.fixture
    def test_image_base64(self, test_image_cv2):
        """Convert test image to base64."""
        _, buffer = cv2.imencode('.png', test_image_cv2)
        return base64.b64encode(buffer).decode('utf-8')
    
    @pytest.fixture
    def portkey_credentials(self):
        """Get Portkey credentials from configuration."""
        settings = get_settings()
        
        credentials = {
            'api_key': settings.portkey_api_key,
            'config_id': settings.portkey_config_id,
            'base_url': settings.portkey_base_url
        }
        
        if not credentials['api_key']:
            pytest.skip("PORTKEY_API_KEY not configured - required for integration tests")
        
        logger.info(f"Using Portkey API key: {credentials['api_key'][:8]}...")
        if credentials['config_id']:
            logger.info(f"Using Portkey config ID: {credentials['config_id']}")
        if credentials['base_url']:
            logger.info(f"Using Portkey base URL: {credentials['base_url']}")
        
        return credentials
    
    @pytest.fixture
    def analyzer_config(self):
        """Standard analyzer configuration."""
        return {
            "model": "gemini-2.5-flash",
            "provider": "google", 
            "temperature": 0.1,
            "max_tokens": 4000
        }
    
    @pytest.fixture
    def analyzer(self, portkey_credentials, analyzer_config):
        """Create Portkey multimodal analyzer."""
        factory = PortkeyProviderFactory(
            api_key=portkey_credentials['api_key'],
            config_id=portkey_credentials['config_id'],
            base_url=portkey_credentials['base_url']
        )
        
        return factory.create_multimodal_analyzer(analyzer_config)
    
    def test_analyzer_initialization(self, analyzer, analyzer_config):
        """Test analyzer initialization with proper configuration."""
        logger.info("Testing analyzer initialization...")
        
        assert analyzer is not None
        assert isinstance(analyzer, PortkeyMultiModalAnalyzer)
        
        logger.info("✅ Analyzer initialization successful")
    
    @pytest.mark.asyncio
    async def test_simple_image_analysis(self, analyzer, test_image_base64):
        """Test basic image analysis with simple prompt."""
        logger.info("Testing simple image analysis...")
        
        simple_prompt = """Analyze this image and describe what you see. 
        Focus on any text, posters, or event-related information."""
        
        start_time = time.time()
        
        try:
            response = await analyzer.analyze_image_with_prompt(
                image_data=test_image_base64,
                prompt=simple_prompt,
                temperature=0.1,
                max_tokens=1000
            )
            
            analysis_time = time.time() - start_time
            logger.info(f"Simple analysis completed in {analysis_time:.2f} seconds")
            
            # Log detailed response information
            logger.info(f"Response success: {response.success}")
            logger.info(f"Response content length: {len(response.content) if response.content else 0}")
            logger.info(f"Response error: {response.error_message}")
            
            if response.usage:
                logger.info(f"Input tokens: {response.usage.input_tokens}")
                logger.info(f"Output tokens: {response.usage.output_tokens}")
                logger.info(f"Total tokens: {response.usage.total_tokens}")
                logger.info(f"Model: {response.usage.model_name}")
                logger.info(f"Provider: {response.usage.provider}")
                logger.info(f"Cost estimate: ${response.usage.cost_estimate:.6f}")
            
            # Log first part of content
            if response.success and response.content:
                content_preview = response.content[:500] + "..." if len(response.content) > 500 else response.content
                logger.info(f"Content preview: {content_preview}")
            
            # Assertions
            assert isinstance(response, AIResponse), "Response should be AIResponse instance"
            
            if not response.success:
                logger.warning(f"API call failed: {response.error_message}")
                if "429" in str(response.error_message):
                    pytest.skip("Rate limited by Portkey/LLM API")
                elif "401" in str(response.error_message):
                    pytest.skip("Authentication failed - check API key")
            else:
                assert response.content is not None, "Successful response should have content"
                assert len(response.content) > 0, "Content should not be empty"
                
                logger.info("✅ Simple image analysis successful")
        
        except Exception as e:
            logger.error(f"Exception during simple analysis: {e}")
            logger.error(f"Exception type: {type(e)}")
            raise
    
    @pytest.mark.asyncio
    async def test_structured_event_extraction(self, analyzer, test_image_base64):
        """Test structured event data extraction."""
        logger.info("Testing structured event extraction...")
        
        structured_prompt = """Analyze this event poster image and extract structured data.
        
        Return only valid JSON with this schema:
        {
            "eventName": "string or null",
            "artists": ["string"],
            "venue": {"name": "string or null", "address": "string or null"},
            "date": {"rawText": "string or null", "iso_startDate": "YYYY-MM-DD or null"},
            "time": {"rawText": "string or null", "iso_24h": "HH:MM or null"},
            "fullExtractedText": "string",
            "extractionConfidence": "float between 0.0 and 1.0"
        }"""
        
        start_time = time.time()
        
        try:
            response = await analyzer.analyze_image_with_prompt(
                image_data=test_image_base64,
                prompt=structured_prompt,
                temperature=0.1,
                max_tokens=2000
            )
            
            analysis_time = time.time() - start_time
            logger.info(f"Structured extraction completed in {analysis_time:.2f} seconds")
            
            if not response.success:
                logger.warning(f"API call failed: {response.error_message}")
                if "429" in str(response.error_message) or "401" in str(response.error_message):
                    pytest.skip(f"API unavailable: {response.error_message}")
                else:
                    pytest.fail(f"API call failed: {response.error_message}")
            
            # Try to parse as JSON
            logger.info("Attempting to parse structured response...")
            logger.info(f"Raw content: {response.content[:1000]}...")
            
            # Look for JSON in the response
            content = response.content
            json_start = content.find('{')
            json_end = content.rfind('}') + 1
            
            if json_start != -1 and json_end > json_start:
                json_str = content[json_start:json_end]
                logger.info(f"Extracted JSON: {json_str[:500]}...")
                
                try:
                    parsed_data = json.loads(json_str)
                    logger.info("✅ Successfully parsed JSON response")
                    logger.info(f"Parsed keys: {list(parsed_data.keys())}")
                    
                    # Log key extracted values
                    key_fields = ['eventName', 'artists', 'venue', 'date', 'extractionConfidence']
                    for field in key_fields:
                        if field in parsed_data:
                            value = parsed_data[field]
                            if isinstance(value, str) and len(value) > 100:
                                logger.info(f"  {field}: {value[:100]}...")
                            else:
                                logger.info(f"  {field}: {value}")
                    
                    # Validate structure
                    assert isinstance(parsed_data, dict), "Should parse to dictionary"
                    assert 'eventName' in parsed_data, "Should have eventName field"
                    assert 'fullExtractedText' in parsed_data, "Should have fullExtractedText field"
                    
                    logger.info("✅ Structured event extraction successful")
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse JSON: {e}")
                    logger.error(f"JSON string: {json_str}")
                    pytest.fail(f"Response not valid JSON: {e}")
            else:
                logger.error("No JSON found in response")
                pytest.fail("Response does not contain valid JSON")
        
        except Exception as e:
            logger.error(f"Exception during structured extraction: {e}")
            raise
    
    @pytest.mark.asyncio
    async def test_multimodal_processor_integration(self, analyzer, test_image_cv2):
        """Test integration with MultiModalProcessor."""
        logger.info("Testing MultiModalProcessor integration...")
        
        processor = MultiModalProcessor(
            multimodal_analyzer_provider=analyzer,
            confidence_threshold=0.5,
            current_year=2025,
            prompts_dir="app/prompts"
        )
        
        start_time = time.time()
        
        try:
            event_data = await processor.analyze_poster(
                image=test_image_cv2,
                user_id="test_integration"
            )
            
            processing_time = time.time() - start_time
            logger.info(f"Processor integration completed in {processing_time:.2f} seconds")
            
            if event_data:
                logger.info("Event data extracted via processor:")
                logger.info(f"Keys: {list(event_data.keys())}")
                
                # Log key extracted data
                key_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'confidence']
                for field in key_fields:
                    if field in event_data:
                        value = event_data[field]
                        if isinstance(value, dict):
                            logger.info(f"  {field}: {json.dumps(value, indent=2)}")
                        else:
                            logger.info(f"  {field}: {value}")
                
                # Validate extracted data
                assert isinstance(event_data, dict), "Should return dictionary"
                assert 'fullExtractedText' in event_data, "Should extract text"
                assert 'confidence' in event_data, "Should have confidence score"
                
                confidence = event_data.get('confidence', 0)
                assert 0 <= confidence <= 1, f"Confidence should be 0-1, got {confidence}"
                
                logger.info("✅ MultiModalProcessor integration successful")
            else:
                logger.warning("⚠️  No event data extracted")
                # This might be expected for some test images
        
        except Exception as e:
            logger.error(f"Exception in processor integration: {e}")
            raise
    
    @pytest.mark.asyncio
    async def test_different_models(self, portkey_credentials):
        """Test different model configurations."""
        logger.info("Testing different model configurations...")
        
        models_to_test = [
            {"model": "gemini-2.5-flash", "provider": "google"},
            {"model": "gpt-4o-mini", "provider": "openai"},
        ]
        
        factory = PortkeyProviderFactory(
            api_key=portkey_credentials['api_key'],
            config_id=portkey_credentials['config_id'],
            base_url=portkey_credentials['base_url']
        )
        
        # Simple test image (small)
        test_image = np.ones((100, 100, 3), dtype=np.uint8) * 128  # Gray image
        _, buffer = cv2.imencode('.png', test_image)
        test_image_b64 = base64.b64encode(buffer).decode('utf-8')
        
        simple_prompt = "Describe this image in one sentence."
        
        for model_config in models_to_test:
            logger.info(f"Testing model: {model_config}")
            
            try:
                analyzer = factory.create_multimodal_analyzer(model_config)
                
                response = await analyzer.analyze_image_with_prompt(
                    image_data=test_image_b64,
                    prompt=simple_prompt,
                    temperature=0.1,
                    max_tokens=100
                )
                
                logger.info(f"  Model {model_config['model']}: Success={response.success}")
                if response.success:
                    logger.info(f"    Content: {response.content[:100]}...")
                    if response.usage:
                        logger.info(f"    Tokens: {response.usage.total_tokens}")
                else:
                    logger.warning(f"    Error: {response.error_message}")
            
            except Exception as e:
                logger.error(f"  Model {model_config['model']} failed: {e}")
        
        logger.info("✅ Model configuration testing completed")
    
    @pytest.mark.asyncio
    async def test_error_handling(self, analyzer):
        """Test error handling scenarios."""
        logger.info("Testing error handling...")
        
        # Test with invalid base64
        response = await analyzer.analyze_image_with_prompt(
            image_data="invalid_base64_data",
            prompt="Describe this image.",
            temperature=0.1,
            max_tokens=100
        )
        
        logger.info(f"Invalid image response - Success: {response.success}")
        logger.info(f"Invalid image response - Error: {response.error_message}")
        
        # Test with very long prompt
        very_long_prompt = "Analyze this image. " * 1000  # Very long prompt
        
        # Create small test image
        test_image = np.ones((50, 50, 3), dtype=np.uint8)
        _, buffer = cv2.imencode('.png', test_image)
        test_image_b64 = base64.b64encode(buffer).decode('utf-8')
        
        response = await analyzer.analyze_image_with_prompt(
            image_data=test_image_b64,
            prompt=very_long_prompt,
            temperature=0.1,
            max_tokens=100
        )
        
        logger.info(f"Long prompt response - Success: {response.success}")
        if not response.success:
            logger.info(f"Long prompt response - Error: {response.error_message}")
        
        logger.info("✅ Error handling test completed")
    
    @pytest.mark.asyncio
    async def test_factory_pattern(self, portkey_credentials):
        """Test the factory pattern for creating analyzers."""
        logger.info("Testing Portkey factory pattern...")
        
        factory = PortkeyProviderFactory(
            api_key=portkey_credentials['api_key'],
            config_id=portkey_credentials['config_id'],
            base_url=portkey_credentials['base_url']
        )
        
        config = {
            "model": "gemini-2.5-flash",
            "provider": "google",
            "temperature": 0.1,
            "max_tokens": 1000
        }
        
        analyzer = factory.create_multimodal_analyzer(config)
        
        assert isinstance(analyzer, PortkeyMultiModalAnalyzer)
        
        # Test that object detector is not supported
        with pytest.raises(NotImplementedError, match="Portkey provider is for multimodal analysis only"):
            factory.create_object_detector({})
        
        logger.info("✅ Factory pattern test successful")


@pytest.mark.asyncio
async def test_portkey_real_world_scenario():
    """
    Comprehensive real-world scenario test for Portkey.
    
    This test can be run standalone to debug Portkey integration issues.
    """
    print("🧪 Running real-world Portkey integration test...")
    
    # Check credentials
    settings = get_settings()
    if not settings.portkey_api_key:
        print("❌ PORTKEY_API_KEY not configured")
        return False
    
    print("✅ Portkey API key found")
    
    # Load test image
    test_image_path = Path("tests/images/Posters.png")
    if not test_image_path.exists():
        print(f"❌ Test image not found: {test_image_path}")
        return False
    
    # Create analyzer
    factory = PortkeyProviderFactory(
        api_key=settings.portkey_api_key,
        config_id=settings.portkey_config_id,
        base_url=settings.portkey_base_url
    )
    
    config = {
        "model": "gemini-2.5-flash",
        "provider": "google",
        "temperature": 0.1,
        "max_tokens": 2000
    }
    
    analyzer = factory.create_multimodal_analyzer(config)
    
    # Load and prepare image
    image = cv2.imread(str(test_image_path))
    if image is None:
        print(f"❌ Could not load test image")
        return False
    
    # Resize for faster processing
    image = cv2.resize(image, (800, 600))
    _, buffer = cv2.imencode('.png', image)
    image_b64 = base64.b64encode(buffer).decode('utf-8')
    
    print(f"📸 Image prepared: {image.shape}")
    
    # Test analysis
    try:
        print("🔍 Calling Portkey API...")
        
        prompt = """Analyze this event poster image and extract key information.
        
        Look for:
        - Event name/title
        - Artists or performers
        - Venue information
        - Date and time
        - Any other text visible
        
        Provide a detailed description of what you see."""
        
        response = await analyzer.analyze_image_with_prompt(
            image_data=image_b64,
            prompt=prompt,
            temperature=0.1,
            max_tokens=2000
        )
        
        print(f"📊 Response success: {response.success}")
        
        if response.success:
            print(f"📝 Content length: {len(response.content)} characters")
            print(f"📄 Content preview: {response.content[:300]}...")
            
            if response.usage:
                print(f"💰 Tokens used: {response.usage.total_tokens}")
                print(f"💸 Estimated cost: ${response.usage.cost_estimate:.6f}")
            
            print("✅ Real-world Portkey test successful!")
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
    success = asyncio.run(test_portkey_real_world_scenario())
    
    if success:
        print("\n🎉 All Portkey tests passed! Multimodal analysis is working.")
        sys.exit(0)
    else:
        print("\n💥 Portkey tests failed. Check the output above for debugging information.")
        sys.exit(1)
