#!/usr/bin/env python3
"""
Debug script to test the simplified system step by step
"""

import os
import sys
import logging
import asyncio
from pathlib import Path

# Set up detailed logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

async def debug_pipeline():
    """Debug the complete pipeline step by step."""
    
    print("🔍 DEBUGGING SIMPLIFIED SYSTEM")
    print("=" * 60)
    
    try:
        # Import after setting up logging
        from app.core.config import get_settings
        from app.pipeline import EventPosterPipeline
        from app.core.prompt_manager import PromptManager
        
        print("\n📋 Step 1: Check Configuration")
        settings = get_settings()
        
        openrouter_key = settings.get_secret('OPENROUTER_API_KEY')
        huggingface_key = settings.get_secret('HUGGINGFACE_API_TOKEN')
        
        print(f"✅ OpenRouter API Key: {'Set' if openrouter_key else '❌ MISSING'}")
        print(f"✅ HuggingFace API Key: {'Set' if huggingface_key else '❌ MISSING'}")
        
        if not openrouter_key or not huggingface_key:
            print("❌ Missing API keys! Check your .env file")
            return False
            
        print("\n📋 Step 2: Check Prompt System")
        pm = PromptManager()
        stats = pm.get_prompt_stats()
        print(f"✅ Prompt system: {stats['complexity']} mode")
        print(f"✅ Prompt length: {stats['total_prompt_length']} chars")
        print(f"✅ Heuristics: {stats['heuristic_modules']} modules")
        
        full_prompt = pm.get_full_prompt()
        print(f"\n📄 Sample prompt (first 200 chars):")
        print(full_prompt[:200] + "...")
        
        print("\n📋 Step 3: Initialize Pipeline")
        pipeline = EventPosterPipeline(
            enable_segmented_validation=False  # Keep it simple
        )
        print("✅ Pipeline initialized successfully")
        
        print("\n📋 Step 4: Check Health")
        health = await pipeline.health_check()
        print(f"Pipeline health: {health['pipeline']}")
        
        for component, status in health['components'].items():
            print(f"  - {component}: {status}")
        
        print("\n📋 Step 5: Test Image Processing")
        
        # Look for test image
        test_image_paths = [
            "tests/images/Posters.png",
            "village_coffee_poster_wall_16_aug_2025.jpg"
        ]
        
        test_image = None
        for path in test_image_paths:
            if os.path.exists(path):
                test_image = path
                print(f"✅ Found test image: {path}")
                break
        
        if not test_image:
            print(f"❌ No test image found. Checked: {test_image_paths}")
            print("Please ensure you have a test image available.")
            return False
        
        print(f"\n📋 Step 6: Process Test Image")
        print(f"Processing: {test_image}")
        
        result = await pipeline.process_image(test_image)
        
        print(f"\n📊 RESULTS:")
        print(f"✅ Total posters detected: {result.get('total_posters', 0)}")
        print(f"✅ Events extracted: {len(result.get('events', []))}")
        print(f"✅ Processing time: {result.get('processing_time', 'N/A')}")
        print(f"✅ Success: {result.get('success', False)}")
        
        if result.get('error'):
            print(f"❌ Error: {result['error']}")
        
        if result.get('events'):
            print(f"\n📋 Event Details:")
            for i, event in enumerate(result['events']):
                print(f"  Event {i+1}:")
                print(f"    Name: {event.get('eventName', 'N/A')}")
                print(f"    Artists: {event.get('artists', [])}")
                print(f"    Venue: {event.get('venue', {}).get('name', 'N/A')}")
                print(f"    Date: {event.get('date', {}).get('rawText', 'N/A')}")
        
        debug_paths = result.get('debug_poster_paths', [])
        if debug_paths:
            print(f"\n🖼️  Debug images saved: {len(debug_paths)}")
            for path in debug_paths:
                print(f"  - {path}")
        
        return True
        
    except Exception as e:
        print(f"❌ Debug failed: {e}")
        logger.exception("Debug error details:")
        return False

if __name__ == "__main__":
    success = asyncio.run(debug_pipeline())
    if success:
        print("\n✅ Debug completed successfully!")
    else:
        print("\n❌ Debug failed - check the output above")
