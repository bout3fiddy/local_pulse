#!/usr/bin/env python3
"""
Run complete enrichment pipeline locally for a specific poster.

Purpose:
    Orchestrates the complete pipeline:
    1. Clear existing poster data from local database
    2. Download poster image from GCS
    3. Run Stage 1: Detection + Vision Analysis
    4. Run Stage 2: Entity Enrichment
    5. Display results summary

Usage:
    poetry run python scripts/local/run_full_pipeline.py <poster_id>
    
Example:
    poetry run python scripts/local/run_full_pipeline.py f2e9441d-eb1a-4c3b-9c96-05bf78bb640f
"""

import asyncio
import logging
import os
import sys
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


async def run_full_pipeline(poster_id: str):
    """
    Run complete pipeline for a poster_id from GCS.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @return: Success status
    @rtype: bool
    """
    import time
    overall_start = time.time()
    
    logger.info("=" * 80)
    logger.info("LOCAL FULL PIPELINE: POSTER FROM GCS")
    logger.info("=" * 80)
    logger.info("")
    logger.info(f"📋 Poster ID: {poster_id}")
    logger.info("")
    
    try:
        # Import functions directly to avoid __init__.py issues
        import importlib.util
        
        # Step 1: Clear existing poster data
        logger.info("STEP 1: Clearing existing poster data...")
        clear_poster_path = Path(__file__).parent / "clear_poster.py"
        spec = importlib.util.spec_from_file_location("clear_poster", clear_poster_path)
        clear_poster_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(clear_poster_module)
        success = await clear_poster_module.clear_poster(poster_id)
        if not success:
            logger.warning("⚠️  Poster not found (this is OK for first run)")
        logger.info("")
        
        # Step 2: Download poster from GCS
        logger.info("STEP 2: Downloading poster from GCS...")
        download_poster_path = Path(__file__).parent / "download_poster.py"
        spec = importlib.util.spec_from_file_location("download_poster", download_poster_path)
        download_poster_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(download_poster_module)
        local_file = await download_poster_module.download_poster(poster_id)
        logger.info("")
        
        # Step 3: Run Stage 1 (bypass duplicate detection for re-enrichment)
        logger.info("STEP 3: Running Stage 1 (Detection + Vision)...")
        run_stage1_path = Path(__file__).parent / "run_stage1.py"
        spec = importlib.util.spec_from_file_location("run_stage1", run_stage1_path)
        run_stage1_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_stage1_module)
        stage1_poster_id = await run_stage1_module.run_stage1(local_file, bypass_duplicate_detection=True)
        
        if not stage1_poster_id:
            logger.error("❌ Stage 1 failed")
            return False
        
        # Verify poster_id matches
        if stage1_poster_id != poster_id:
            logger.warning(f"⚠️  Warning: Stage 1 created new poster_id={stage1_poster_id}")
            logger.warning(f"   Expected: {poster_id}")
            logger.warning(f"   This is normal if poster was not in local DB")
            poster_id = stage1_poster_id
        
        logger.info("")
        
        # Step 4: Run Stage 2
        logger.info("STEP 4: Running Stage 2 (Enrichment)...")
        run_stage2_path = Path(__file__).parent / "run_stage2.py"
        spec = importlib.util.spec_from_file_location("run_stage2", run_stage2_path)
        run_stage2_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run_stage2_module)
        success = await run_stage2_module.run_stage2(poster_id)
        
        if not success:
            logger.error("❌ Stage 2 failed")
            return False
        
        # Final summary
        overall_time = time.time() - overall_start
        
        logger.info("")
        logger.info("=" * 80)
        logger.info("✅ COMPLETE PIPELINE FINISHED!")
        logger.info("=" * 80)
        logger.info("")
        logger.info(f"⏱️  Total time: {overall_time:.2f}s")
        logger.info(f"📋 Poster ID: {poster_id}")
        logger.info("")
        logger.info("View results:")
        logger.info(f"   http://localhost:8000/event/{poster_id}")
        logger.info("")
        logger.info("Next steps:")
        logger.info("   1. Start local frontend:")
        logger.info("      poetry run python scripts/local/start_frontend.sh")
        logger.info("   2. Visit the URL above to see enriched event")
        logger.info("")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Pipeline failed: {e}", exc_info=True)
        return False


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/run_full_pipeline.py <poster_id>")
        logger.error("")
        logger.error("Example:")
        logger.error("   poetry run python scripts/local/run_full_pipeline.py f2e9441d-eb1a-4c3b-9c96-05bf78bb640f")
        return 1
    
    poster_id = sys.argv[1]
    
    success = await run_full_pipeline(poster_id)
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

