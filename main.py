#!/usr/bin/env python3
"""
Local Pulse - Image Processing

Main script for processing images using the Local Pulse poster analysis module.
Can process a single image file or all images in a directory.

This script demonstrates how to use Local Pulse for single image or batch
processing and serves as an example of the module's capabilities.

Usage:
    # Process a single image
    poetry run python main.py --input /path/to/image.jpg
    
    # Process all images in a directory
    poetry run python main.py --input /path/to/images/
    
    # Or directly:
    python main.py --input /path/to/image.jpg

@author: Local Pulse Team
@version: 3.0.0
"""

import argparse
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


def setup_logging():
    """Setup logging for image processing."""
    setup_logger(verbose=True, log_level='INFO')
    logger = get_logger()
    
    # Log startup banner
    logger.info("=" * 60)
    logger.info("🚀 Local Pulse - Image Processing")
    logger.info(f"📦 Version: {local_pulse.__version__}")
    logger.info(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)


def parse_arguments() -> argparse.Namespace:
    """
    Parse command line arguments.
    
    @return: Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="Local Pulse - Process images for poster analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Process a single image
    python main.py --input /path/to/poster.jpg
    
    # Process all images in a directory
    python main.py --input /path/to/images/
    
    # Process images in current ./images directory (legacy mode)
    python main.py --input ./images/
        """
    )
    
    parser.add_argument(
        '--input',
        type=str,
        required=True,
        help='Path to image file or directory containing images to process'
    )
    
    return parser.parse_args()


def validate_environment(input_path: str) -> bool:
    """
    Validate that required environment variables and input path exist.
    
    @param input_path: Path to input file or directory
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
    
    # Check input path
    input_path_obj = Path(input_path)
    if not input_path_obj.exists():
        logger.error(f"❌ Input path not found: {input_path}")
        return False
    
    if input_path_obj.is_file():
        # Check if it's a valid image file
        valid_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.webp'}
        if input_path_obj.suffix.lower() not in valid_extensions:
            logger.error(f"❌ Input file is not a supported image format: {input_path}")
            return False
        logger.info(f"✅ Single image file validated: {input_path}")
    elif input_path_obj.is_dir():
        logger.info(f"✅ Directory validated: {input_path}")
    else:
        logger.error(f"❌ Input path is neither a file nor directory: {input_path}")
        return False
    
    logger.info("✅ Environment validation passed")
    return True


def discover_images(input_path: str) -> List[str]:
    """
    Discover image files from the input path (single file or directory).
    
    @param input_path: Path to input file or directory
    @return: List of image file paths
    """
    logger = get_logger()
    
    input_path_obj = Path(input_path)
    image_paths = []
    
    if input_path_obj.is_file():
        # Single image file
        image_paths = [str(input_path_obj)]
        logger.info(f"📸 Processing single image: {input_path_obj.name}")
    elif input_path_obj.is_dir():
        # Directory of images
        image_paths = find_images_in_directory(input_path_obj, recursive=False)
        
        if not image_paths:
            logger.warning(f"⚠️ No images found in {input_path}")
            return []
        
        logger.info(f"📸 Discovered {len(image_paths)} images:")
    
    # Display information about discovered images
    for i, path in enumerate(image_paths, 1):
        try:
            info = get_image_info(path)
            size_str = format_file_size(info['file_size_bytes'])
            if len(image_paths) == 1:
                # Single image - show detailed info
                logger.info(f"   📄 {info['filename']} ({info['width']}x{info['height']}, {size_str})")
            else:
                # Multiple images - show list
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


def save_individual_event_file(result: Dict[str, Any], image_path: str):
    """
    Save events from a single image to an individual JSON file in parsed_events folder.
    
    @param result: Processing result for a single image
    @param image_path: Original image file path
    """
    logger = get_logger()
    
    try:
        # Create parsed_events directory if it doesn't exist
        parsed_events_dir = Path("parsed_events")
        parsed_events_dir.mkdir(exist_ok=True)
        
        # Generate output filename based on image name (without extension)
        image_name = Path(image_path).stem
        output_file = parsed_events_dir / f"{image_name}.json"
        
        # Create the individual file structure
        individual_file_content = {
            "image_info": {
                "filename": Path(image_path).name,
                "filepath": image_path,
                "processed_timestamp": result.get('metadata', {}).get('analysis_timestamp', datetime.now().isoformat())
            },
            "processing_status": {
                "success": result['success'],
                "processing_time_seconds": result['processing_time_seconds'],
                "error": result.get('error'),
                "error_type": result.get('error_type')
            },
            "events": result['events'],
            "metadata": result.get('metadata', {})
        }
        
        # Save the individual file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(individual_file_content, f, indent=2, ensure_ascii=False)
        
        file_size = format_file_size(os.path.getsize(output_file))
        events_count = len(result['events'])
        logger.info(f"📄 Individual events saved: {output_file.name} ({events_count} events, {file_size})")
        
    except Exception as e:
        logger.error(f"❌ Failed to save individual events file for {Path(image_path).name}: {e}")


def save_results(results: Dict[str, Any], output_file: str = "batch_results.json"):
    """
    Save batch processing results to JSON file and individual event files.
    
    @param results: Results dictionary
    @param output_file: Output file path for batch results
    """
    logger = get_logger()
    
    try:
        # Save batch results file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        
        file_size = format_file_size(os.path.getsize(output_file))
        logger.info(f"💾 Batch results saved to: {output_file} ({file_size})")
        
        # Save individual event files for each processed image
        individual_results = results.get('individual_results', [])
        if individual_results:
            logger.info(f"📄 Saving individual event files for {len(individual_results)} images...")
            
            for result in individual_results:
                # Extract image path from metadata
                image_path = result.get('metadata', {}).get('image_path')
                if image_path and result['success']:
                    save_individual_event_file(result, image_path)
                elif image_path and not result['success']:
                    # Save failed results too, for completeness
                    save_individual_event_file(result, image_path)
        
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
    """Main image processing function."""
    try:
        # Parse command line arguments
        args = parse_arguments()
        
        # Setup logging
        setup_logging()
        logger = get_logger()
        
        logger.info(f"📂 Input path: {args.input}")
        
        # Validate environment
        if not validate_environment(args.input):
            logger.error("❌ Environment validation failed. Please check your setup.")
            sys.exit(1)
        
        # Discover images
        image_paths = discover_images(args.input)
        if not image_paths:
            logger.error("❌ No images found to process.")
            sys.exit(1)
        
        # Processing configuration
        is_single_image = len(image_paths) == 1
        config = {
            'confidence_threshold': 0.4,
            'max_tokens': 3000,
            'temperature': 0.1,
            'verbose': is_single_image,  # More verbose for single image processing
            # current_year will default to datetime.now().year automatically
        }
        
        # Process images
        if is_single_image:
            # Single image processing
            logger.info("🎯 Processing single image")
            result = await process_single_image(image_paths[0], config)
            
            # Create a batch-like result structure for consistency
            results = {
                "batch_results": {
                    "total_images": 1,
                    "successful_images": 1 if result['success'] else 0,
                    "failed_images": 0 if result['success'] else 1,
                    "total_events_extracted": len(result['events']) if result['success'] else 0,
                    "total_processing_time_seconds": result['processing_time_seconds'],
                    "average_time_per_image": result['processing_time_seconds'],
                    "success_rate": 1.0 if result['success'] else 0.0
                },
                "individual_results": [result],
                "metadata": {
                    "batch_timestamp": datetime.now().isoformat(),
                    "package_version": local_pulse.__version__,
                    "configuration": config
                }
            }
        else:
            # Batch processing
            logger.info(f"📦 Processing batch of {len(image_paths)} images")
            results = await process_all_images(image_paths, config)
        
        # Save and summarize results
        save_results(results)
        print_summary(results)
        
        processing_type = "Single image" if is_single_image else "Batch"
        logger.info(f"🎉 {processing_type} processing completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("🛑 Image processing interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"💥 Image processing failed with unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Run the main function
    asyncio.run(main())
