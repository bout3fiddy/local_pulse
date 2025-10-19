"""
Batch ingest all poster images from images/ folder.

@summary: Process all poster images through the cloud ingestion + enrichment pipeline.
"""

import asyncio
import subprocess
import sys
from pathlib import Path
from datetime import datetime
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).parent.parent


async def ingest_single_poster(image_path: Path) -> dict:
    """
    Ingest a single poster through the cloud pipeline.
    
    @type image_path: Path
    @param image_path: Path to poster image
    
    @rtype: dict
    @return: Result dict with status, poster_id, time
    """
    logger.info(f"📸 Processing: {image_path.name}")
    
    try:
        result = subprocess.run(
            ['./scripts/run_cloud_pipeline.sh', str(image_path)],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout per poster
        )
        
        if result.returncode == 0:
            logger.info(f"✅ Success: {image_path.name}")
            return {
                'image': image_path.name,
                'status': 'success',
                'output': result.stdout[-200:] if len(result.stdout) > 200 else result.stdout
            }
        else:
            logger.error(f"❌ Failed: {image_path.name}")
            logger.error(f"   Error: {result.stderr[-200:]}")
            return {
                'image': image_path.name,
                'status': 'failed',
                'error': result.stderr[-200:]
            }
            
    except subprocess.TimeoutExpired:
        logger.error(f"⏱️  Timeout: {image_path.name}")
        return {
            'image': image_path.name,
            'status': 'timeout'
        }
    except Exception as e:
        logger.error(f"💥 Error processing {image_path.name}: {e}")
        return {
            'image': image_path.name,
            'status': 'error',
            'error': str(e)
        }


async def main():
    """Process all poster images."""
    
    # Find all images (exclude duplicate_images folder)
    images_dir = PROJECT_ROOT / 'images'
    image_files = []
    
    for ext in ['*.jpg', '*.jpeg', '*.JPG', '*.JPEG', '*.png', '*.PNG']:
        image_files.extend(images_dir.glob(ext))
    
    # Filter out duplicate_images
    image_files = [f for f in image_files if 'duplicate_images' not in str(f)]
    image_files.sort()
    
    total = len(image_files)
    
    logger.info("=" * 80)
    logger.info("BATCH POSTER INGESTION - Cloud Pipeline")
    logger.info("=" * 80)
    logger.info(f"📊 Total images to process: {total}")
    logger.info(f"📁 Source directory: {images_dir}")
    logger.info("")
    
    if total == 0:
        logger.error("No images found!")
        return
    
    # Process all images
    results = []
    for idx, image_path in enumerate(image_files, 1):
        logger.info(f"\n{'='*80}")
        logger.info(f"Processing {idx}/{total}")
        logger.info(f"{'='*80}")
        
        result = await ingest_single_poster(image_path)
        results.append(result)
        
        # Small delay between images to avoid overwhelming the API
        if idx < total:
            await asyncio.sleep(2)
    
    # Summary
    logger.info(f"\n\n{'='*80}")
    logger.info("BATCH PROCESSING COMPLETE")
    logger.info(f"{'='*80}")
    
    success_count = sum(1 for r in results if r['status'] == 'success')
    failed_count = sum(1 for r in results if r['status'] == 'failed')
    timeout_count = sum(1 for r in results if r['status'] == 'timeout')
    error_count = sum(1 for r in results if r['status'] == 'error')
    
    logger.info(f"✅ Success: {success_count}/{total}")
    logger.info(f"❌ Failed: {failed_count}/{total}")
    logger.info(f"⏱️  Timeout: {timeout_count}/{total}")
    logger.info(f"💥 Error: {error_count}/{total}")
    
    if failed_count > 0:
        logger.info(f"\n❌ Failed images:")
        for r in results:
            if r['status'] == 'failed':
                logger.info(f"   - {r['image']}")
    
    logger.info("")
    logger.info(f"🚀 Next step: View results at http://localhost:8000")
    logger.info("")


if __name__ == "__main__":
    asyncio.run(main())

