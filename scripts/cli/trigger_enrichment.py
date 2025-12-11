#!/usr/bin/env python3
"""
Quick script to trigger enrichment for a specific poster_id.

Usage:
    python scripts/trigger_enrichment.py <poster_id>
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def enrich_poster(poster_id: str):
    """Trigger full enrichment pipeline for a poster."""
    logger.info(f"🚀 Starting enrichment for poster_id={poster_id}")
    
    # Get database pool and config
    db_pool = await get_database_pool()
    enrichment_config = load_config()
    
    try:
        # Stage 2: Pre-enrichment
        logger.info("📸 Stage 2: Pre-enrichment...")
        pre_processor = PreEnrichmentProcessor(db_pool, enrichment_config)
        pre_result = await pre_processor.process(poster_id)
        
        if pre_result.success:
            logger.info(f"✅ Pre-enrichment completed ({pre_result.processing_time:.2f}s)")
            
            # Stage 3: Deep enrichment
            logger.info("📸 Stage 3: Deep enrichment...")
            deep_processor = DeepEnrichmentProcessor(db_pool, enrichment_config)
            deep_result = await deep_processor.process(poster_id)
            
            if deep_result.success:
                logger.info(f"✅ Deep enrichment completed ({deep_result.processing_time:.2f}s, {deep_result.entities_enriched} entities)")
                logger.info(f"✅ Full enrichment pipeline complete for {poster_id}")
            else:
                logger.warning(f"⚠️  Deep enrichment failed: {deep_result.error}")
        else:
            logger.error(f"❌ Pre-enrichment failed: {pre_result.error}")
            
    except Exception as e:
        logger.error(f"❌ Enrichment failed: {e}", exc_info=True)
    finally:
        await db_pool.close()


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/trigger_enrichment.py <poster_id>")
        sys.exit(1)
    
    poster_id = sys.argv[1]
    asyncio.run(enrich_poster(poster_id))


if __name__ == "__main__":
    main()
