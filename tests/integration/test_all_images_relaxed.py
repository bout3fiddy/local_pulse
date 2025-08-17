#!/usr/bin/env python3
"""
Relaxed Test Suite - Testing with more lenient settings

This version disables duplicate detection and uses more relaxed validation
to see if we can get better results from the test images.
"""

import os
import sys
import logging
import asyncio
import time
from pathlib import Path
from typing import List, Dict, Any
import glob

# Set up detailed logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


async def test_relaxed_settings():
    """Test with relaxed settings."""
    
    print("🔧 RELAXED SETTINGS TEST")
    print("=" * 60)
    print("Changes made:")
    print("- ✅ Lowered poster detection confidence: 0.7 → 0.4")
    print("- ✅ Lowered poster detector threshold: 0.5 → 0.3") 
    print("- ✅ Reduced min poster size: 100 → 50 pixels")
    print("- ✅ Lowered validation confidence: 0.3 → 0.1")
    print("- ✅ Disabled duplicate detection for testing")
    print("=" * 60)
    
    try:
        from app.core.config import get_settings
        from app.pipeline import EventPosterPipeline
        
        # Initialize pipeline with relaxed settings
        print("\n📋 Initializing Pipeline with Relaxed Settings")
        pipeline = EventPosterPipeline(
            enable_preprocessing=False,  # Disable pre-processing (including duplicate detection)
            enable_segmented_validation=False
        )
        print("✅ Pipeline initialized (pre-processing disabled)")
        
        # Find test images
        test_images_dir = "tests/images"
        image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.JPG', '*.JPEG', '*.PNG']
        
        image_files = []
        for ext in image_extensions:
            pattern = os.path.join(test_images_dir, ext)
            image_files.extend(glob.glob(pattern))
        
        image_files.sort()
        print(f"\n📋 Found {len(image_files)} test images")
        
        # Test each image
        total_posters = 0
        total_events = 0
        
        for i, image_path in enumerate(image_files):
            print(f"\n🖼️  Testing {i+1}/{len(image_files)}: {Path(image_path).name}")
            print("-" * 50)
            
            start_time = time.time()
            result = await pipeline.process_image(image_path)
            processing_time = time.time() - start_time
            
            posters = result.get('total_posters', 0)
            events = len(result.get('events', []))
            success = result.get('success', False)
            error = result.get('error')
            
            total_posters += posters
            total_events += events
            
            print(f"📊 Results:")
            print(f"   Status: {'✅ SUCCESS' if success and events > 0 else '❌ FAILED'}")
            print(f"   Posters: {posters}")
            print(f"   Events: {events}")
            print(f"   Time: {processing_time:.2f}s")
            
            if error:
                print(f"   Error: {error}")
            
            if events > 0:
                print(f"   📋 Events found:")
                for j, event in enumerate(result.get('events', [])):
                    print(f"      {j+1}. {event.get('eventName', 'N/A')}")
            
            # Check debug images
            debug_paths = result.get('debug_poster_paths', [])
            if debug_paths:
                print(f"   🖼️  Debug images: {len(debug_paths)}")
        
        print(f"\n" + "="*60)
        print(f"📈 RELAXED SETTINGS SUMMARY")
        print(f"="*60)
        print(f"Total Images: {len(image_files)}")
        print(f"Total Posters Detected: {total_posters}")
        print(f"Total Events Extracted: {total_events}")
        print(f"Success Rate: {(total_events / max(len(image_files), 1)) * 100:.1f}%")
        
        if total_events > 0:
            print(f"🎉 SUCCESS: System is working with relaxed settings!")
        elif total_posters > 0:
            print(f"⚠️  PARTIAL: Posters detected but no events extracted")
            print(f"💡 Suggestion: Check prompt effectiveness or validation criteria")
        else:
            print(f"❌ DETECTION ISSUE: No posters detected in any images")
            print(f"💡 Suggestions:")
            print(f"   - Images might not contain clear poster-like objects")
            print(f"   - Try different object detection models")
            print(f"   - Check if images have poster-like content")
        
        return total_events > 0
        
    except Exception as e:
        print(f"❌ Test failed: {e}")
        logger.exception("Test error:")
        return False


if __name__ == "__main__":
    success = asyncio.run(test_relaxed_settings())
    print(f"\n{'🎉 Success!' if success else '💡 Check suggestions above'}")
    sys.exit(0 if success else 1)
