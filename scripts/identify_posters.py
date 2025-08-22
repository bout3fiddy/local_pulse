#!/usr/bin/env python3
"""
Identify Posters - Image Segmentation Script

Processes images from URLs to detect and extract individual posters,
saving segmented poster crops to the ./segmented_posters directory.

This script focuses only on the poster detection and segmentation pipeline,
without performing multimodal analysis.

Usage:
    # Process a single image URL
    poetry run python identify_posters.py --url "https://example.com/poster.jpg"
    
    # Process multiple image URLs from a text file (one URL per line)
    poetry run python identify_posters.py --file urls.txt

@author: Local Pulse Team  
@version: 3.0.0
"""

import argparse
import asyncio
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
from local_pulse.utils.image_processing import load_image_from_bytes, get_image_info
from local_pulse.utils.file_operations import ensure_directory_exists, format_file_size, is_image_file, find_images_in_directory
from local_pulse.services.analysis.poster_detection import detect_and_extract_posters
from local_pulse.utils.logger import setup_logger, get_logger
from local_pulse.config import get_config


class URLError(Exception):
    """Exception for URL processing errors."""
    pass


def setup_logging():
    """Setup logging for poster identification."""
    setup_logger(verbose=True, log_level='INFO')
    logger = get_logger()
    
    # Log startup banner
    logger.info("=" * 60)
    logger.info("🔍 Local Pulse - Poster Identification")
    logger.info(f"📦 Version: {local_pulse.__version__}")
    logger.info(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("=" * 60)


def parse_arguments() -> argparse.Namespace:
    """
    Parse command line arguments.
    
    @return: Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="Local Pulse - Identify and extract posters from images",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Process a single image URL
    python identify_posters.py "https://example.com/poster.jpg"
    
    # Process a single image file
    python identify_posters.py "./images/poster.jpg"
    
    # Process multiple URLs from a file
    python identify_posters.py "urls.txt"
    
    # Process all images in a directory
    python identify_posters.py "./images/"
        """
    )
    
    parser.add_argument(
        'input',
        type=str,
        help='URL, file path, directory path, or text file containing URLs'
    )
    
    parser.add_argument(
        '--output',
        type=str,
        default='./segmented_posters',
        help='Output directory for segmented posters (default: ./segmented_posters)'
    )
    
    parser.add_argument(
        '--confidence',
        type=float,
        default=0.4,
        help='Confidence threshold for poster detection (default: 0.4)'
    )
    
    return parser.parse_args()


def validate_environment() -> bool:
    """
    Validate that required environment variables exist.
    
    @return: True if environment is valid, False otherwise
    """
    logger = get_logger()
    
    # Check API keys
    replicate_key = os.getenv('REPLICATE_API_KEY')
    
    if not replicate_key:
        logger.error("❌ REPLICATE_API_KEY environment variable not set")
        logger.error("   This is required for poster detection using Grounding DINO")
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
            'User-Agent': 'Local-Pulse-Bot/1.0 (Image Processing)'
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


def save_poster_crop(poster_crop: np.ndarray, output_dir: Path, base_name: str, poster_idx: int) -> str:
    """
    Save a poster crop to the output directory.
    
    @param poster_crop: Poster crop image array
    @param output_dir: Output directory path
    @param base_name: Base filename (derived from URL)
    @param poster_idx: Poster index (1-based)
    @return: Path to saved file
    """
    logger = get_logger()
    
    try:
        # Ensure output directory exists
        ensure_directory_exists(output_dir)
        
        # Generate filename
        if poster_idx == 1:
            filename = f"{base_name}_poster.png"
        else:
            filename = f"{base_name}_poster_{poster_idx}.png"
        
        output_path = output_dir / filename
        
        # Save image with high quality
        success = cv2.imwrite(str(output_path), poster_crop, [cv2.IMWRITE_PNG_COMPRESSION, 1])
        
        if not success:
            raise Exception("cv2.imwrite failed")
        
        # Get file size for logging
        file_size = os.path.getsize(output_path)
        height, width = poster_crop.shape[:2]
        
        logger.info(f"💾 Saved poster {poster_idx}: {filename} ({width}x{height}, {format_file_size(file_size)})")
        
        return str(output_path)
        
    except Exception as e:
        logger.error(f"❌ Failed to save poster crop {poster_idx}: {e}")
        raise


async def process_single_url(url: str, session: Optional[aiohttp.ClientSession], config: dict, output_dir: Path) -> dict:
    """
    Process a single image URL or local file and extract posters.
    
    @param url: Image URL or file:// URL
    @param session: aiohttp client session (optional for local files)
    @param config: Configuration dictionary
    @param output_dir: Output directory for saved posters
    @return: Processing results
    """
    logger = get_logger()
    start_time = time.perf_counter()
    
    try:
        # Generate base filename from URL
        url_path = Path(url.split('/')[-1].split('?')[0])  # Remove query params
        base_name = url_path.stem if url_path.suffix else url_path.name
        if not base_name:
            base_name = f"image_{int(time.time())}"
        
        logger.info(f"🔄 Processing URL: {url}")
        logger.info(f"📁 Base name: {base_name}")
        
        # Download image
        image = await download_image_from_url(url, session)
        
        # Detect and extract posters
        poster_crops = await detect_and_extract_posters(image, config)
        
        # Save each poster crop
        saved_files = []
        for i, poster_crop in enumerate(poster_crops, 1):
            try:
                saved_path = save_poster_crop(poster_crop, output_dir, base_name, i)
                saved_files.append(saved_path)
            except Exception as e:
                logger.error(f"❌ Failed to save poster {i}: {e}")
        
        processing_time = time.perf_counter() - start_time
        
        result = {
            "success": True,
            "url": url,
            "base_name": base_name,
            "posters_detected": len(poster_crops),
            "posters_saved": len(saved_files),
            "saved_files": saved_files,
            "processing_time_seconds": round(processing_time, 3),
            "error": None
        }
        
        logger.info(f"✅ Successfully processed: {len(poster_crops)} posters detected, {len(saved_files)} saved")
        return result
        
    except Exception as e:
        processing_time = time.perf_counter() - start_time
        error_msg = str(e)
        
        logger.error(f"❌ Failed to process {url}: {error_msg}")
        
        return {
            "success": False,
            "url": url,
            "base_name": base_name if 'base_name' in locals() else "unknown",
            "posters_detected": 0,
            "posters_saved": 0,
            "saved_files": [],
            "processing_time_seconds": round(processing_time, 3),
            "error": error_msg
        }


async def process_all_urls(urls: List[str], config: dict, output_dir: Path) -> dict:
    """
    Process all URLs and return summary results.
    
    @param urls: List of image URLs
    @param config: Configuration dictionary
    @param output_dir: Output directory for saved posters
    @return: Summary results
    """
    logger = get_logger()
    batch_start_time = time.perf_counter()
    
    logger.info(f"🚀 Starting batch processing of {len(urls)} URLs")
    
    results = []
    total_posters = 0
    successful_urls = 0
    failed_urls = 0
    
    # Check if we need HTTP session for any URLs
    needs_session = any(not url.startswith('file://') for url in urls)
    
    if needs_session:
        # Create persistent session for HTTP downloads
        timeout = aiohttp.ClientTimeout(total=30)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            
            # Process URLs sequentially to be respectful to servers
            for i, url in enumerate(urls, 1):
                logger.info(f"\n--- Image {i}/{len(urls)} ---")
                
                result = await process_single_url(url, session, config, output_dir)
                results.append(result)
                
                if result['success']:
                    successful_urls += 1
                    total_posters += result['posters_detected']
                else:
                    failed_urls += 1
                
                # Small delay between URLs to be respectful to web servers
                if i < len(urls) and not url.startswith('file://'):
                    await asyncio.sleep(1)
    else:
        # All are local files, no session needed
        for i, url in enumerate(urls, 1):
            logger.info(f"\n--- Image {i}/{len(urls)} ---")
            
            result = await process_single_url(url, None, config, output_dir)
            results.append(result)
            
            if result['success']:
                successful_urls += 1
                total_posters += result['posters_detected']
            else:
                failed_urls += 1
    
    total_time = time.perf_counter() - batch_start_time
    
    # Generate summary
    summary = {
        "batch_results": {
            "total_urls": len(urls),
            "successful_urls": successful_urls,
            "failed_urls": failed_urls,
            "total_posters_detected": total_posters,
            "total_processing_time_seconds": round(total_time, 3),
            "average_time_per_url": round(total_time / len(urls), 3) if urls else 0,
            "success_rate": round(successful_urls / len(urls), 3) if urls else 0
        },
        "individual_results": results,
        "metadata": {
            "batch_timestamp": datetime.now().isoformat(),
            "package_version": local_pulse.__version__,
            "output_directory": str(output_dir),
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
    logger.info("📊 POSTER IDENTIFICATION SUMMARY")
    logger.info("=" * 60)
    logger.info(f"🌐 Total URLs processed: {batch['total_urls']}")
    logger.info(f"✅ Successful: {batch['successful_urls']}")
    logger.info(f"❌ Failed: {batch['failed_urls']}")
    logger.info(f"🎯 Success rate: {batch['success_rate']:.1%}")
    logger.info(f"🔍 Total posters detected: {batch['total_posters_detected']}")
    logger.info(f"⏱️  Total processing time: {batch['total_processing_time_seconds']:.2f}s")
    logger.info(f"⚡ Average time per URL: {batch['average_time_per_url']:.2f}s")
    logger.info(f"📁 Output directory: {results['metadata']['output_directory']}")
    logger.info("=" * 60)


async def main():
    """Main poster identification function."""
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
        
        # Setup output directory
        output_dir = Path(args.output)
        logger.info(f"📁 Output directory: {output_dir}")
        
        # Configuration for poster detection
        config = get_config(
            confidence_threshold=args.confidence,
            graceful_fallback=True,  # Use full image if no posters detected
            min_poster_size=50,  # Minimum poster size in pixels
            replicate_prompt='poster',  # Search term for Grounding DINO
        )
        
        # Process URLs
        results = await process_all_urls(urls, config, output_dir)
        
        # Print summary
        print_summary(results)
        
        logger.info("🎉 Poster identification completed successfully!")
        
    except KeyboardInterrupt:
        logger.info("🛑 Poster identification interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"💥 Poster identification failed with unexpected error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Run the main function
    asyncio.run(main())
