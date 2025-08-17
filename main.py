#!/usr/bin/env python3
"""
Local Pulse - Batch Image Processing

Main script for processing all images in the ./images directory using the
Local Pulse poster analysis module.

This script demonstrates how to use Local Pulse for batch processing and
serves as an example of the module's capabilities.

Usage:
    poetry run python main.py
    
    # Or directly:
    python main.py

@author: Local Pulse Team
@version: 3.0.0
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any

# Add the project root to Python path for imports
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import local_pulse
from local_pulse.utils import find_images_in_directory, get_image_info, format_file_size
from local_pulse.logger import setup_logger, get_logger


def setup_batch_logging():
    """Setup logging for batch processing."""
    setup_logger(verbose=True, log_level='INFO')
    logger = get_logger()
    
    # Log startup banner
    logger.info("=" * 60)
    logger.info("🚀 Local Pulse - Batch Image Processing")
    logger.info(f"📦 Version: {local_pulse.__version__}")
    logger.info(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)


def validate_environment() -> bool:
    """
    Validate that required environment variables and directories exist.
    
    @return: True if environment is valid, False otherwise
    """
    logger = get_logger()
    
    # Check API keys
    openrouter_key = os.getenv('OPENROUTER_API_KEY')
    replicate_key = os.getenv('REPLICATE_API_KEY')
    
    if not openrouter_key:
        logger.error("❌ OPENROUTER_API_KEY environment variable not set")
        return False
    
    if not replicate_key:
        logger.error("❌ REPLICATE_API_KEY environment variable not set")
        return False
    
    # Check images directory
    images_dir = Path("images")
    if not images_dir.exists():
        logger.error(f"❌ Images directory not found: {images_dir}")
        return False
    
    logger.info("✅ Environment validation passed")
    return True


def discover_images() -> List[str]:
    """
    Discover all image files in the images directory.
    
    @return: List of image file paths
    """
    logger = get_logger()
    
    images_dir = Path("images")
    image_paths = find_images_in_directory(images_dir, recursive=False)
    
    if not image_paths:
        logger.warning(f"⚠️ No images found in {images_dir}")
        return []
    
    logger.info(f"📸 Discovered {len(image_paths)} images:")
    for i, path in enumerate(image_paths, 1):
        try:
            info = get_image_info(path)
            size_str = format_file_size(info['file_size_bytes'])
            logger.info(f"   {i:2d}. {info['filename']} ({info['width']}x{info['height']}, {size_str})")
        except Exception as e:
            logger.warning(f"   {i:2d}. {Path(path).name} (error getting info: {e})")
    
    return image_paths


async def process_single_image(image_path: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process a single image and return results.
    
    @param image_path: Path to image file
    @param config: Processing configuration
    @return: Processing results
    """
    logger = get_logger()
    filename = Path(image_path).name
    
    logger.info(f"🔄 Processing: {filename}")
    
    try:
        # Use the local_pulse module to analyze the image
        result = await local_pulse.analyze_poster(
            image_path=image_path,
            confidence_threshold=config.get('confidence_threshold', 0.4),
            max_tokens=config.get('max_tokens', 3000),
            temperature=config.get('temperature', 0.1),
            verbose=config.get('verbose', False)  # Reduce verbosity for batch processing
        )
        
        # Log results summary
        if result['success']:
            events_count = len(result['events'])
            processing_time = result['processing_time_seconds']
            logger.info(f"✅ {filename}: {events_count} events extracted in {processing_time:.2f}s")
            
            # Log first event name if available
            if result['events']:
                first_event = result['events'][0]
                event_name = first_event.get('eventName', 'N/A')
                confidence = first_event.get('extractionConfidence', 0.0)
                logger.info(f"   📄 First event: {event_name} (confidence: {confidence:.3f})")
            
        else:
            processing_time = result['processing_time_seconds']
            error = result.get('error', 'Unknown error')
            logger.error(f"❌ {filename}: Failed in {processing_time:.2f}s - {error}")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ {filename}: Unexpected error - {e}")
        return {
            "success": False,
            "events": [],
            "error": str(e),
            "error_type": "UnexpectedError",
            "processing_time_seconds": 0,
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat()
            }
        }


async def process_all_images(image_paths: List[str], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process all images and return aggregated results.
    
    @param image_paths: List of image file paths
    @param config: Processing configuration
    @return: Aggregated results
    """
    logger = get_logger()
    batch_start_time = time.perf_counter()
    
    logger.info(f"🚀 Starting batch processing of {len(image_paths)} images")
    
    results = []
    total_events = 0
    successful_images = 0
    failed_images = 0
    
    # Process images sequentially to avoid overwhelming APIs
    for i, image_path in enumerate(image_paths, 1):
        logger.info(f"\n--- Image {i}/{len(image_paths)} ---")
        
        result = await process_single_image(image_path, config)
        results.append(result)
        
        if result['success']:
            successful_images += 1
            total_events += len(result['events'])
        else:
            failed_images += 1
        
        # Small delay between images to be respectful to APIs
        if i < len(image_paths):
            await asyncio.sleep(1)
    
    total_time = time.perf_counter() - batch_start_time
    
    # Generate summary
    summary = {
        "batch_results": {
            "total_images": len(image_paths),
            "successful_images": successful_images,
            "failed_images": failed_images,
            "total_events_extracted": total_events,
            "total_processing_time_seconds": round(total_time, 3),
            "average_time_per_image": round(total_time / len(image_paths), 3) if image_paths else 0,
            "success_rate": round(successful_images / len(image_paths), 3) if image_paths else 0
        },
        "individual_results": results,
        "metadata": {
            "batch_timestamp": datetime.now().isoformat(),
            "package_version": local_pulse.__version__,
            "configuration": config
        }
    }
    
    return summary


def save_results(results: Dict[str, Any], output_file: str = "batch_results.json"):
    """
    Save batch processing results to JSON file.
    
    @param results: Results dictionary
    @param output_file: Output file path
    """
    logger = get_logger()
    
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        
        file_size = format_file_size(os.path.getsize(output_file))
        logger.info(f"💾 Results saved to: {output_file} ({file_size})")
        
    except Exception as e:
        logger.error(f"❌ Failed to save results: {e}")


def print_summary(results: Dict[str, Any]):
    """
    Print a summary of batch processing results.
    
    @param results: Results dictionary
    """
    logger = get_logger()
    batch = results['batch_results']
    
    logger.info("\n" + "=" * 60)
    logger.info("📊 BATCH PROCESSING SUMMARY")
    logger.info("=" * 60)
    logger.info(f"📸 Total images processed: {batch['total_images']}")
    logger.info(f"✅ Successful: {batch['successful_images']}")
    logger.info(f"❌ Failed: {batch['failed_images']}")
    logger.info(f"🎯 Success rate: {batch['success_rate']:.1%}")
    logger.info(f"📄 Total events extracted: {batch['total_events_extracted']}")
    logger.info(f"⏱️  Total processing time: {batch['total_processing_time_seconds']:.2f}s")
    logger.info(f"⚡ Average time per image: {batch['average_time_per_image']:.2f}s")
    logger.info("=" * 60)
    
    # Show top events found
    all_events = []
    for result in results['individual_results']:
        if result['success']:
            all_events.extend(result['events'])
    
    if all_events:
        logger.info("🏆 TOP EVENTS FOUND:")
        # Sort by confidence
        sorted_events = sorted(all_events, key=lambda x: x.get('extractionConfidence', 0), reverse=True)
        
        for i, event in enumerate(sorted_events[:5], 1):
            name = event.get('eventName', 'N/A')
            confidence = event.get('extractionConfidence', 0.0)
            venue = event.get('venue', {}).get('name', 'N/A')
            logger.info(f"   {i}. {name} @ {venue} (confidence: {confidence:.3f})")


async def main():
    """Main batch processing function."""
    try:
        # Setup
        setup_batch_logging()
        logger = get_logger()
        
        # Validate environment
        if not validate_environment():
            logger.error("❌ Environment validation failed. Please check your setup.")
            sys.exit(1)
        
        # Discover images
        image_paths = discover_images()
        if not image_paths:
            logger.error("❌ No images found to process.")
            sys.exit(1)
        
        # Processing configuration
        config = {
            'confidence_threshold': 0.4,  # Slightly lower for batch processing
            'max_tokens': 3000,
            'temperature': 0.1,
            'verbose': False,  # Less verbose for batch processing
            # current_year will default to datetime.now().year automatically
        }
        
        # Process all images
        results = await process_all_images(image_paths, config)
        
        # Save and summarize results
        save_results(results)
        print_summary(results)
        
        logger.info("🎉 Batch processing completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("🛑 Batch processing interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"💥 Batch processing failed with unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Run the main function
    asyncio.run(main())
