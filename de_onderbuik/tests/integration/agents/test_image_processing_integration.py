#!/usr/bin/env python3
"""
Quick test script for ImageProcessingAgent functionality.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.image_processing import ImageProcessingAgent
from de_onderbuik.agent.core.protocols import AgentTask

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = get_logger(__name__)

async def test_image_processing():
    """Test the ImageProcessingAgent with example image."""
    try:
        # Initialize agent
        logger.info("🔧 Initializing ImageProcessingAgent")
        agent = ImageProcessingAgent()
        
        # Test with example image
        image_path = "./example/example_image.JPG" 
        
        if not os.path.exists(image_path):
            logger.error(f"Test image not found: {image_path}")
            return False
        
        logger.info(f"📸 Testing with image: {image_path}")
        
        # Create test task
        task = AgentTask(
            task_id="test_image_processing",
            capability="analyze_multimodal_content",
            payload={"image_path": image_path}
        )
        
        # Execute task
        logger.info("🚀 Executing image processing task")
        result = await agent.execute(task)
        
        if result.status.value == "success":
            logger.info("✅ Image processing completed successfully")
            logger.info(f"📊 Result: {len(result.result.get('extracted_events', []))} events extracted")
            logger.info(f"🔍 Perceptual hash: {result.result.get('perceptual_hash', 'N/A')}")
            logger.info(f"🎯 Detection source: {result.result.get('detection_source', 'N/A')}")
            return True
        else:
            logger.error(f"❌ Image processing failed: {result.error}")
            return False
            
    except Exception as e:
        logger.error(f"💥 Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    # Run test
    success = asyncio.run(test_image_processing())
    sys.exit(0 if success else 1)