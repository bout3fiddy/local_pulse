"""
Simple OpenRouter Integration Test

This module provides a simple test function that can be called by the test runner
to validate the OpenRouter multimodal analysis integration.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import logging
import os
import base64

logger = logging.getLogger(__name__)


async def test_openrouter_real_world_scenario():
    """
    Simple test for OpenRouter multimodal analysis integration.
    
    Returns:
        bool: True if test passes, False otherwise
    """
    try:
        # Check if API key is available
        api_key = os.getenv('OPENROUTER_API_KEY')
        if not api_key:
            logger.warning("OPENROUTER_API_KEY not found, skipping test")
            return False
        
        from app.providers.openrouter_provider import OpenRouterMultiModalAnalyzer
        
        # Test configuration
        config = {
            "model": "google/gemini-2.5-flash-lite",
            "provider": "openrouter",
            "temperature": 0.1,
            "max_tokens": 1000
        }
        
        # Create analyzer
        analyzer = OpenRouterMultiModalAnalyzer(api_key, config)
        
        # Test with a simple base64 image (1x1 pixel)
        test_image = base64.b64encode(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x00\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82').decode()
        
        # Simple prompt
        prompt = "Describe what you see in this image."
        
        # Run analysis
        response = await analyzer.analyze_multimodal(
            image_data=test_image,
            prompt=prompt,
            user_id="test_user"
        )
        
        # Basic validation
        if response.success:
            logger.info("✅ OpenRouter test passed")
            return True
        else:
            logger.warning(f"❌ OpenRouter test failed: {response.error}")
            return False
            
    except Exception as e:
        logger.error(f"❌ OpenRouter test exception: {e}")
        return False


if __name__ == "__main__":
    # Run test directly
    result = asyncio.run(test_openrouter_real_world_scenario())
    exit(0 if result else 1)
