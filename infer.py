#!/usr/bin/env python3
"""
Infer - Multimodal Event Extraction Script

Processes images from URLs using multimodal inference to extract event information,
printing structured JSON results to the console without saving files.

This script focuses only on the multimodal analysis pipeline,
without performing poster detection or segmentation.

Usage:
    # Process a single image URL
    poetry run python infer.py --url "https://example.com/poster.jpg"
    
    # Process multiple image URLs from a text file (one URL per line)
    poetry run python infer.py --file urls.txt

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
from typing import List, Optional
import aiohttp
import cv2
import numpy as np

# Add the project root to Python path for imports
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

import local_pulse
from local_pulse.utils.image_processing import load_image_from_bytes
from local_pulse.utils.file_operations import format_file_size, is_image_file, find_images_in_directory
from local_pulse.services.llm_interpret_poster_and_create_json import analyze_poster_complete
from local_pulse.logger import setup_logger, get_logger
from local_pulse.config import get_config


class URLError(Exception):
    """Exception for URL processing errors."""
    pass


def setup_logging():
    """Setup logging for multimodal inference."""
    setup_logger(verbose=True, log_level='INFO')
    logger = get_logger()
    
    # Log startup banner
    logger.info("=" * 60)
    logger.info("🧠 Local Pulse - Multimodal Inference")
    logger.info(f"📦 Version: {local_pulse.__version__}")
    logger.info(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)


def parse_arguments() -> argparse.Namespace:
    """
    Parse command line arguments.
    
    @return: Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="Local Pulse - Extract event information from images using multimodal inference",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Process a single image URL
    python infer.py "https://example.com/poster.jpg"
    
    # Process a single image file
    python infer.py "./images/poster.jpg"
    
    # Process multiple URLs from a file
    python infer.py "urls.txt"
    
    # Process all images in a directory
    python infer.py "./images/"
    
    # Use a different model
    python infer.py "poster.jpg" --model "anthropic/claude-3.5-sonnet"
        """
    )
    
    parser.add_argument(
        'input',
        type=str,
        help='URL, file path, directory path, or text file containing URLs'
    )
    
    parser.add_argument(
        '--model',
        type=str,
        default='google/gemini-2.0-flash-exp',
        help='OpenRouter model to use (default: google/gemini-2.0-flash-exp)'
    )
    
    parser.add_argument(
        '--max-tokens',
        type=int,
        default=3000,
        help='Maximum tokens for LLM response (default: 3000)'
    )
    
    parser.add_argument(
        '--temperature',
        type=float,
        default=0.1,
        help='Temperature for LLM generation (default: 0.1)'
    )
    
    parser.add_argument(
        '--pretty',
        action='store_true',
        help='Pretty print JSON output'
    )
    
    return parser.parse_args()


def validate_environment() -> bool:
    """
    Validate that required environment variables exist.
    
    @return: True if environment is valid, False otherwise
    """
    logger = get_logger()
    
    # Check API keys
    openrouter_key = os.getenv('OPENROUTER_API_KEY')
    
    if not openrouter_key:
        logger.error("❌ OPENROUTER_API_KEY environment variable not set")
        logger.error("   This is required for multimodal analysis")
        return False
    
    logger.info("✅ Environment validation passed")
    return True


async def download_image_from_url(url: str, session: Optional[aiohttp.ClientSession] = None) -> np.ndarray:
    """
    Download and load an image from URL or local file.
    
    @param url: Image URL or file:// URL
    @param session: aiohttp client session (optional for file:// URLs)
    @return: Loaded image as numpy array
    @raise URLError: If download or loading fails
    """
    logger = get_logger()
    
    try:
        logger.info(f"📥 Loading image from: {url}")
        
        # Handle local file URLs
        if url.startswith('file://'):
            file_path = url[7:]  # Remove 'file://' prefix
            logger.info(f"📂 Loading local file: {file_path}")
            
            if not Path(file_path).exists():
                raise URLError(f"Local file not found: {file_path}")
            
            # Load image directly from file
            from local_pulse.utils.image_processing import load_image
            image = load_image(file_path)
            
            height, width = image.shape[:2]
            file_size = Path(file_path).stat().st_size
            logger.info(f"✅ Loaded local file: {format_file_size(file_size)}")
            logger.info(f"📐 Image dimensions: {width}x{height}")
            
            return image
        
        # Handle HTTP/HTTPS URLs
        if session is None:
            raise URLError("HTTP session required for web URLs")
        
        # Set reasonable timeout and headers
        timeout = aiohttp.ClientTimeout(total=30)
        headers = {
            'User-Agent': 'Local-Pulse-Bot/1.0 (Event Extraction)'
        }
        
        async with session.get(url, timeout=timeout, headers=headers) as response:
            if response.status != 200:
                raise URLError(f"Failed to download image: HTTP {response.status}")
            
            # Check content type
            content_type = response.headers.get('content-type', '')
            if not content_type.startswith('image/'):
                logger.warning(f"⚠️ Unexpected content type: {content_type}")
            
            # Download image data
            image_bytes = await response.read()
            
            if len(image_bytes) == 0:
                raise URLError("Downloaded image is empty")
            
            logger.info(f"✅ Downloaded {format_file_size(len(image_bytes))} from URL")
            
            # Load image from bytes
            image = load_image_from_bytes(image_bytes)
            
            height, width = image.shape[:2]
            logger.info(f"📐 Image dimensions: {width}x{height}")
            
            return image
            
    except asyncio.TimeoutError:
        raise URLError(f"Timeout downloading image from: {url}")
    except aiohttp.ClientError as e:
        raise URLError(f"Network error downloading image: {e}")
    except Exception as e:
        raise URLError(f"Error processing image from URL: {e}")


def load_urls_from_file(file_path: str) -> List[str]:
    """
    Load URLs from a text file.
    
    @param file_path: Path to text file containing URLs
    @return: List of URLs
    @raise URLError: If file cannot be read
    """
    logger = get_logger()
    
    try:
        file_path_obj = Path(file_path)
        
        if not file_path_obj.exists():
            raise URLError(f"File not found: {file_path}")
        
        with open(file_path_obj, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        # Filter and clean URLs
        urls = []
        for i, line in enumerate(lines, 1):
            line = line.strip()
            
            # Skip empty lines and comments
            if not line or line.startswith('#'):
                continue
            
            # Basic URL validation
            if not (line.startswith('http://') or line.startswith('https://')):
                logger.warning(f"⚠️ Line {i}: Invalid URL format: {line}")
                continue
            
            urls.append(line)
        
        logger.info(f"📂 Loaded {len(urls)} URLs from {file_path}")
        return urls
        
    except Exception as e:
        raise URLError(f"Error reading URLs from file: {e}")


async def process_single_url(url: str, session: Optional[aiohttp.ClientSession], config: dict, pretty_print: bool) -> dict:
    """
    Process a single image URL or local file and extract event information.
    
    @param url: Image URL or file:// URL
    @param session: aiohttp client session (optional for local files)
    @param config: Configuration dictionary
    @param pretty_print: Whether to pretty print JSON output
    @return: Processing results
    """
    logger = get_logger()
    start_time = time.perf_counter()
    
    try:
        logger.info(f"🔄 Processing URL: {url}")
        
        # Download image
        image = await download_image_from_url(url, session)
        
        # Analyze image with multimodal model
        event_data = await analyze_poster_complete(image, config)
        
        processing_time = time.perf_counter() - start_time
        
        if event_data:
            # Prepare result with metadata
            result = {
                "success": True,
                "url": url,
                "event_data": event_data,
                "processing_time_seconds": round(processing_time, 3),
                "error": None
            }
            
            confidence = event_data.get('extractionConfidence', 0.0)
            event_name = event_data.get('eventName', 'N/A')
            logger.info(f"✅ Successfully extracted: '{event_name}' (confidence: {confidence:.3f})")
            
            # Print JSON result to console
            print("\n" + "="*60)
            print(f"📄 EVENT EXTRACTED FROM: {url}")
            print("="*60)
            
            if pretty_print:
                print(json.dumps(event_data, indent=2, ensure_ascii=False))
            else:
                print(json.dumps(event_data, ensure_ascii=False))
                
            print("="*60 + "\n")
            
        else:
            result = {
                "success": False,
                "url": url,
                "event_data": None,
                "processing_time_seconds": round(processing_time, 3),
                "error": "No event data could be extracted"
            }
            
            logger.warning(f"⚠️ No event data extracted from {url}")
            
            # Print failure message
            print(f"\n❌ NO EVENT DATA EXTRACTED FROM: {url}\n")
        
        return result
        
    except Exception as e:
        processing_time = time.perf_counter() - start_time
        error_msg = str(e)
        
        logger.error(f"❌ Failed to process {url}: {error_msg}")
        
        # Print error message
        print(f"\n❌ ERROR PROCESSING: {url}")
        print(f"   Error: {error_msg}\n")
        
        return {
            "success": False,
            "url": url,
            "event_data": None,
            "processing_time_seconds": round(processing_time, 3),
            "error": error_msg
        }


async def process_all_urls(urls: List[str], config: dict, pretty_print: bool) -> dict:
    """
    Process all URLs and return summary results.
    
    @param urls: List of image URLs
    @param config: Configuration dictionary
    @param pretty_print: Whether to pretty print JSON output
    @return: Summary results
    """
    logger = get_logger()
    batch_start_time = time.perf_counter()
    
    logger.info(f"🚀 Starting batch processing of {len(urls)} URLs")
    
    results = []
    successful_extractions = 0
    failed_extractions = 0
    
    # Check if we need HTTP session for any URLs
    needs_session = any(not url.startswith('file://') for url in urls)
    
    if needs_session:
        # Create persistent session for HTTP downloads
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            
            # Process URLs sequentially to be respectful to servers
            for i, url in enumerate(urls, 1):
                logger.info(f"\n--- Image {i}/{len(urls)} ---")
                
                result = await process_single_url(url, session, config, pretty_print)
                results.append(result)
                
                if result['success'] and result['event_data']:
                    successful_extractions += 1
                else:
                    failed_extractions += 1
                
                # Small delay between URLs to be respectful to web servers
                if i < len(urls) and not url.startswith('file://'):
                    await asyncio.sleep(1)
    else:
        # All are local files, no session needed
        for i, url in enumerate(urls, 1):
            logger.info(f"\n--- Image {i}/{len(urls)} ---")
            
            result = await process_single_url(url, None, config, pretty_print)
            results.append(result)
            
            if result['success'] and result['event_data']:
                successful_extractions += 1
            else:
                failed_extractions += 1
    
    total_time = time.perf_counter() - batch_start_time
    
    # Generate summary
    summary = {
        "batch_results": {
            "total_urls": len(urls),
            "successful_extractions": successful_extractions,
            "failed_extractions": failed_extractions,
            "total_processing_time_seconds": round(total_time, 3),
            "average_time_per_url": round(total_time / len(urls), 3) if urls else 0,
            "success_rate": round(successful_extractions / len(urls), 3) if urls else 0
        },
        "individual_results": results,
        "metadata": {
            "batch_timestamp": datetime.now().isoformat(),
            "package_version": local_pulse.__version__,
            "configuration": config
        }
    }
    
    return summary


def print_summary(results: dict):
    """
    Print a summary of batch processing results.
    
    @param results: Results dictionary
    """
    logger = get_logger()
    batch = results['batch_results']
    
    logger.info("\n" + "=" * 60)
    logger.info("📊 MULTIMODAL INFERENCE SUMMARY")
    logger.info("=" * 60)
    logger.info(f"🌐 Total URLs processed: {batch['total_urls']}")
    logger.info(f"✅ Successful extractions: {batch['successful_extractions']}")
    logger.info(f"❌ Failed extractions: {batch['failed_extractions']}")
    logger.info(f"🎯 Success rate: {batch['success_rate']:.1%}")
    logger.info(f"⏱️  Total processing time: {batch['total_processing_time_seconds']:.2f}s")
    logger.info(f"⚡ Average time per URL: {batch['average_time_per_url']:.2f}s")
    logger.info("=" * 60)
    
    # Show extracted event names
    extracted_events = []
    for result in results['individual_results']:
        if result['success'] and result.get('event_data'):
            event_name = result['event_data'].get('eventName', 'N/A')
            confidence = result['event_data'].get('extractionConfidence', 0.0)
            extracted_events.append((event_name, confidence))
    
    if extracted_events:
        logger.info("🎉 EXTRACTED EVENTS:")
        for i, (event_name, confidence) in enumerate(extracted_events, 1):
            logger.info(f"   {i}. {event_name} (confidence: {confidence:.3f})")


async def main():
    """Main multimodal inference function."""
    try:
        # Parse command line arguments
        args = parse_arguments()
        
        # Setup logging
        setup_logging()
        logger = get_logger()
        
        # Validate environment
        if not validate_environment():
            logger.error("❌ Environment validation failed. Please check your setup.")
            sys.exit(1)
        
        # Auto-detect input type and prepare URLs
        input_path = args.input
        urls = []
        
        if input_path.startswith(('http://', 'https://')):
            # Single URL
            urls = [input_path]
            logger.info(f"🌐 Processing single URL: {input_path}")
        
        elif Path(input_path).is_file():
            # Check if it's an image file or URL file
            if is_image_file(input_path):
                # Single image file - convert to local file URL
                abs_path = Path(input_path).resolve()
                urls = [f"file://{abs_path}"]
                logger.info(f"📸 Processing single image file: {input_path}")
            else:
                # Assume it's a URL file
                urls = load_urls_from_file(input_path)
                logger.info(f"📂 Processing {len(urls)} URLs from file: {input_path}")
        
        elif Path(input_path).is_dir():
            # Directory of images - convert to local file URLs
            image_paths = find_images_in_directory(input_path, recursive=False)
            urls = [f"file://{Path(img_path).resolve()}" for img_path in image_paths]
            logger.info(f"📁 Processing {len(urls)} images from directory: {input_path}")
        
        else:
            logger.error(f"❌ Input not found or not recognized: {input_path}")
            logger.error("   Input should be: URL, image file, directory, or text file with URLs")
            sys.exit(1)
        
        if not urls:
            logger.error("❌ No images or URLs found to process.")
            sys.exit(1)
        
        # Configuration for multimodal inference
        config = get_config(
            openrouter_model=args.model,
            max_tokens=args.max_tokens,
            temperature=args.temperature,
            current_year=datetime.now().year,  # Always use current year
        )
        
        logger.info(f"🤖 Using model: {args.model}")
        logger.info(f"🎛️  Max tokens: {args.max_tokens}, Temperature: {args.temperature}")
        
        # Process URLs
        results = await process_all_urls(urls, config, args.pretty)
        
        # Print summary
        print_summary(results)
        
        logger.info("🎉 Multimodal inference completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("🛑 Multimodal inference interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"💥 Multimodal inference failed with unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Run the main function
    asyncio.run(main())
