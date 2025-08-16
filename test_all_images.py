#!/usr/bin/env python3
"""
Comprehensive Test Suite for All Images

This script processes all images in the tests/images folder and provides
detailed analysis of the poster detection and event extraction performance.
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

class ComprehensiveTestRunner:
    """Comprehensive test runner for multiple images."""
    
    def __init__(self, test_images_dir: str = "tests/images"):
        """Initialize the test runner."""
        self.test_images_dir = test_images_dir
        self.results = []
        self.summary_stats = {
            "total_images": 0,
            "successful_images": 0,
            "failed_images": 0,
            "total_posters_detected": 0,
            "total_events_extracted": 0,
            "total_processing_time": 0.0
        }
    
    def find_test_images(self) -> List[str]:
        """Find all image files in the test directory."""
        image_extensions = ['*.png', '*.jpg', '*.jpeg', '*.JPG', '*.JPEG', '*.PNG']
        
        image_files = []
        for ext in image_extensions:
            pattern = os.path.join(self.test_images_dir, ext)
            image_files.extend(glob.glob(pattern))
        
        # Sort for consistent order
        image_files.sort()
        
        logger.info(f"Found {len(image_files)} test images")
        for img in image_files:
            logger.info(f"  - {img}")
            
        return image_files
    
    async def test_single_image(self, image_path: str, pipeline) -> Dict[str, Any]:
        """Test processing of a single image."""
        start_time = time.time()
        
        try:
            logger.info(f"\n{'='*60}")
            logger.info(f"🖼️  PROCESSING: {Path(image_path).name}")
            logger.info(f"{'='*60}")
            
            # Process the image
            result = await pipeline.process_image(image_path)
            
            processing_time = time.time() - start_time
            
            # Extract key metrics
            total_posters = result.get('total_posters', 0)
            events_extracted = len(result.get('events', []))
            success = result.get('success', False)
            error = result.get('error', None)
            debug_paths = result.get('debug_poster_paths', [])
            
            test_result = {
                "image_path": image_path,
                "image_name": Path(image_path).name,
                "success": success,
                "error": error,
                "total_posters": total_posters,
                "events_extracted": events_extracted,
                "processing_time": processing_time,
                "debug_poster_paths": debug_paths,
                "events": result.get('events', [])
            }
            
            # Log results
            logger.info(f"📊 RESULTS for {Path(image_path).name}:")
            logger.info(f"   ✅ Success: {success}")
            logger.info(f"   🎯 Posters detected: {total_posters}")
            logger.info(f"   🎪 Events extracted: {events_extracted}")
            logger.info(f"   ⏱️  Processing time: {processing_time:.2f}s")
            
            if error:
                logger.error(f"   ❌ Error: {error}")
            
            if events_extracted > 0:
                logger.info(f"   📋 Event Details:")
                for i, event in enumerate(result.get('events', [])):
                    logger.info(f"      Event {i+1}:")
                    logger.info(f"        Name: {event.get('eventName', 'N/A')}")
                    logger.info(f"        Artists: {event.get('artists', [])}")
                    logger.info(f"        Venue: {event.get('venue', {}).get('name', 'N/A')}")
                    logger.info(f"        Date: {event.get('date', {}).get('rawText', 'N/A')}")
            
            if debug_paths:
                logger.info(f"   🖼️  Debug images saved: {len(debug_paths)}")
                for path in debug_paths[:3]:  # Show first 3
                    logger.info(f"      - {path}")
                if len(debug_paths) > 3:
                    logger.info(f"      ... and {len(debug_paths) - 3} more")
            
            return test_result
            
        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"❌ Failed to process {Path(image_path).name}: {e}")
            
            return {
                "image_path": image_path,
                "image_name": Path(image_path).name,
                "success": False,
                "error": str(e),
                "total_posters": 0,
                "events_extracted": 0,
                "processing_time": processing_time,
                "debug_poster_paths": [],
                "events": []
            }
    
    async def run_comprehensive_test(self):
        """Run comprehensive test on all images."""
        
        print("🔍 COMPREHENSIVE EVENT POSTER SYSTEM TEST")
        print("=" * 80)
        
        try:
            # Import after setting up logging
            from app.core.config import get_settings
            from app.pipeline import EventPosterPipeline
            
            # Check configuration
            print("\n📋 Step 1: Configuration Check")
            settings = get_settings()
            
            openrouter_key = settings.get_secret('OPENROUTER_API_KEY')
            huggingface_key = settings.get_secret('HUGGINGFACE_API_TOKEN')
            
            print(f"✅ OpenRouter API Key: {'Set' if openrouter_key else '❌ MISSING'}")
            print(f"✅ HuggingFace API Key: {'Set' if huggingface_key else '❌ MISSING'}")
            
            if not openrouter_key or not huggingface_key:
                print("❌ Missing API keys! Check your .env file")
                return False
            
            # Initialize pipeline
            print(f"\n📋 Step 2: Pipeline Initialization")
            pipeline = EventPosterPipeline(
                enable_segmented_validation=False  # Keep it simple
            )
            print("✅ Pipeline initialized successfully")
            
            # Find test images
            print(f"\n📋 Step 3: Finding Test Images")
            test_images = self.find_test_images()
            
            if not test_images:
                print(f"❌ No test images found in {self.test_images_dir}")
                return False
            
            self.summary_stats["total_images"] = len(test_images)
            
            # Process each image
            print(f"\n📋 Step 4: Processing {len(test_images)} Images")
            
            for i, image_path in enumerate(test_images):
                print(f"\n📌 Processing image {i+1}/{len(test_images)}")
                
                result = await self.test_single_image(image_path, pipeline)
                self.results.append(result)
                
                # Update summary stats
                if result["success"] and result["events_extracted"] > 0:
                    self.summary_stats["successful_images"] += 1
                else:
                    self.summary_stats["failed_images"] += 1
                
                self.summary_stats["total_posters_detected"] += result["total_posters"]
                self.summary_stats["total_events_extracted"] += result["events_extracted"]
                self.summary_stats["total_processing_time"] += result["processing_time"]
                
                # Small delay between images to be nice to APIs
                if i < len(test_images) - 1:
                    await asyncio.sleep(1)
            
            # Generate summary report
            self.generate_summary_report()
            
            return True
            
        except Exception as e:
            print(f"❌ Test suite failed: {e}")
            logger.exception("Test suite error details:")
            return False
    
    def generate_summary_report(self):
        """Generate a comprehensive summary report."""
        
        print("\n" + "="*80)
        print("📊 COMPREHENSIVE TEST RESULTS SUMMARY")
        print("="*80)
        
        stats = self.summary_stats
        
        print(f"\n📈 Overall Statistics:")
        print(f"   Total Images Processed: {stats['total_images']}")
        print(f"   Successful Extractions: {stats['successful_images']}")
        print(f"   Failed Extractions: {stats['failed_images']}")
        print(f"   Success Rate: {(stats['successful_images'] / max(stats['total_images'], 1)) * 100:.1f}%")
        print(f"   Total Posters Detected: {stats['total_posters_detected']}")
        print(f"   Total Events Extracted: {stats['total_events_extracted']}")
        print(f"   Total Processing Time: {stats['total_processing_time']:.2f}s")
        print(f"   Average Time per Image: {stats['total_processing_time'] / max(stats['total_images'], 1):.2f}s")
        
        print(f"\n📋 Detailed Results by Image:")
        print("-" * 80)
        
        for result in self.results:
            status = "✅ SUCCESS" if result["success"] and result["events_extracted"] > 0 else "❌ FAILED"
            
            print(f"\n🖼️  {result['image_name']}")
            print(f"   Status: {status}")
            print(f"   Posters: {result['total_posters']}")
            print(f"   Events: {result['events_extracted']}")
            print(f"   Time: {result['processing_time']:.2f}s")
            
            if result["error"]:
                print(f"   Error: {result['error']}")
            
            if result["events_extracted"] > 0:
                print(f"   Event Names: {[e.get('eventName', 'N/A') for e in result['events']]}")
        
        print(f"\n🎯 Performance Analysis:")
        
        if stats['total_posters_detected'] > 0:
            extraction_rate = (stats['total_events_extracted'] / stats['total_posters_detected']) * 100
            print(f"   Event Extraction Rate: {extraction_rate:.1f}% ({stats['total_events_extracted']}/{stats['total_posters_detected']} posters)")
        
        if stats['total_images'] > 0:
            poster_detection_rate = stats['total_posters_detected'] / stats['total_images']
            print(f"   Average Posters per Image: {poster_detection_rate:.1f}")
        
        print(f"\n🏆 System Assessment:")
        
        if stats['successful_images'] == stats['total_images']:
            print("   🌟 EXCELLENT: All images processed successfully!")
        elif stats['successful_images'] >= stats['total_images'] * 0.8:
            print("   🎯 GOOD: Most images processed successfully")
        elif stats['successful_images'] >= stats['total_images'] * 0.5:
            print("   ⚠️  AVERAGE: Some images processed successfully")
        else:
            print("   ⚠️  NEEDS IMPROVEMENT: Many images failed to process")
        
        print(f"\n💡 Recommendations:")
        if stats['failed_images'] > 0:
            print("   - Check failed images for common patterns")
            print("   - Consider adjusting confidence thresholds")
            print("   - Review poster detection accuracy")
        
        if stats['total_events_extracted'] == 0:
            print("   - Review prompt effectiveness")
            print("   - Check validation criteria")
            print("   - Verify AI model responses")
        
        print(f"\n🔍 Debug Information:")
        total_debug_images = sum(len(r["debug_poster_paths"]) for r in self.results)
        print(f"   Debug poster images saved: {total_debug_images}")
        print(f"   Location: debug/segmented_posters/")
        
        print("\n" + "="*80)


async def main():
    """Main function to run comprehensive tests."""
    
    # Run the comprehensive test
    runner = ComprehensiveTestRunner()
    success = await runner.run_comprehensive_test()
    
    if success:
        print("\n🎉 Comprehensive testing completed!")
        print("Check the summary above for detailed results.")
    else:
        print("\n💥 Comprehensive testing failed.")
        print("Check the error messages above.")
    
    return 0 if success else 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
