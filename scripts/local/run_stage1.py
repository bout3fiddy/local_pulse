#!/usr/bin/env python3
"""
Run Stage 1: Detection + Vision Analysis locally.

Purpose:
    Runs the complete Stage 1 pipeline:
    - Poster detection and cropping
    - SSCD deduplication
    - QR code decoding
    - Vision analysis (entity extraction, event context)
    - Website scraping (if QR code found)

Usage:
    poetry run python scripts/local/run_stage1.py <image_path>
"""

import asyncio
import asyncpg
import logging
import os
import sys
import time
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_stage1(image_path: str, bypass_duplicate_detection: bool = False):
    """
    Run Stage 1 pipeline: Detection + Vision Analysis.
    
    @param image_path: Path to poster image file
    @type image_path: str
    @param bypass_duplicate_detection: If True, bypass duplicate detection (useful for re-enrichment)
    @type bypass_duplicate_detection: bool
    @return: Poster ID if successful
    @rtype: Optional[str]
    """
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info("=" * 80)
    logger.info("STAGE 1: DETECTION + VISION ANALYSIS")
    logger.info("=" * 80)
    logger.info("")
    logger.info(f"📸 Image: {image_path}")
    logger.info(f"📊 Database: {database_url.split('@')[1]}")
    if bypass_duplicate_detection:
        logger.info("⚠️  Duplicate detection: BYPASSED (for re-enrichment)")
    logger.info("")
    
    # Validate image exists
    if not Path(image_path).exists():
        logger.error(f"❌ Image not found: {image_path}")
        return None
    
    # Initialize database connection
    db_pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        command_timeout=60
    )
    
    try:
        # Test connection
        async with db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        
        logger.info("")
        
        # Run Stage 1 pipeline
        from apps.ingestion.core.combined_processor import CombinedProcessor
        from dataclasses import dataclass
        
        # Set similarity threshold: 1.1 is impossible to match (similarity is 0-1.0)
        similarity_threshold_value = 1.1 if bypass_duplicate_detection else 0.90
        
        @dataclass
        class CombinedConfig:
            database_url: str = ""  # Will be set below
            vision_model: str = os.getenv("MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025")
            vision_api_key: str = os.getenv("OPENROUTER_API_KEY")
            moondream_api_key: str = os.getenv("MOONDREAM_API_KEY")
            storage_dir: str = "storage/posters"
            similarity_threshold: float = similarity_threshold_value
            batch_size: int = 40
            gcs_bucket: str = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
        
        config = CombinedConfig(database_url=database_url)
        
        # Create processor
        processor = CombinedProcessor(db_pool=db_pool, config=config)
        
        # Process image
        logger.info("🚀 Running combined detection + vision pipeline...")
        start_time = time.time()
        
        result = await processor.process_image(image_path)
        
        processing_time = time.time() - start_time
        
        if not result.accepted:
            logger.error(f"❌ Poster rejected: {result.rejection_reason}")
            return None
        
        poster_id = result.poster_id
        
        logger.info("")
        logger.info(f"✅ Stage 1 complete ({processing_time:.2f}s)")
        logger.info(f"   Poster ID: {poster_id}")
        logger.info(f"   QR URL: {result.qr_url or 'None'}")
        logger.info(f"   Vision completed: {result.vision_completed}")
        logger.info("")
        
        return poster_id
        
    except Exception as e:
        logger.error(f"❌ Stage 1 failed: {e}", exc_info=True)
        return None
        
    finally:
        await db_pool.close()


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/run_stage1.py <image_path>")
        return 1
    
    image_path = sys.argv[1]
    
    poster_id = await run_stage1(image_path)
    
    if poster_id:
        logger.info("=" * 80)
        logger.info("✅ STAGE 1 COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"Next: Run Stage 2 enrichment:")
        logger.info(f"   poetry run python scripts/local/run_stage2.py {poster_id}")
        logger.info("")
        return 0
    else:
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

