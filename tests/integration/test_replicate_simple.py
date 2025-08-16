"""
Simple Replicate Integration Test

This module provides a simple test function that can be called by the test runner
to validate the Replicate YOLOX integration.

@author: AI Assistant
@version: 1.0.0
@since: 2024-12
"""

import asyncio
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


async def test_replicate_real_world_scenario():
    """
    Simple test for Replicate YOLOX integration.
    
    Returns:
        bool: True if test passes, False otherwise
    """
    try:
        # Check if API key is available
        api_key = os.getenv('REPLICATE_API_KEY')
        if not api_key:
            logger.warning("REPLICATE_API_KEY not found, skipping test")
            return False
        
        from app.providers.replicate_provider import ReplicateObjectDetector
        
        # Test configuration
        config = {
            "model": "daanelson/yolox",
            "provider": "replicate",
            "confidence": 0.3,
            "iou": 0.45
        }
        
        # Create detector
        detector = ReplicateObjectDetector(api_key, config)
        
        # Test with a simple base64 image (1x1 pixel)
        import base64
        test_image = base64.b64encode(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x00\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82').decode()
        
        # Run detection
        response = await detector.detect_objects(
            image_data=test_image,
            confidence_threshold=0.5,
            max_detections=5
        )
        
        # Basic validation
        if response.success:
            logger.info("✅ Replicate test passed")
            return True
        else:
            logger.warning(f"❌ Replicate test failed: {response.error}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Replicate test exception: {e}")
        return False


if __name__ == "__main__":
    # Run test directly
    result = asyncio.run(test_replicate_real_world_scenario())
    exit(0 if result else 1)
