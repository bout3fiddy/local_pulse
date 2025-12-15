#!/usr/bin/env python3
"""
Local Ingestion CLI - Run full pipeline locally with verbose logging.

Stages run synchronously (no Pub/Sub):
  Stage 1: SSCD dedupe → QR decode → store locally
  Stage 2: Pre-enrichment (website scrape, vision, venue resolution)
  Stage 3: Deep enrichment (entity ranking, cache, Spotify/SoundCloud)

Usage:
    python scripts/local_ingest.py path/to/poster.jpg \
        --url "https://venue.nl/event" \
        --location "Utrecht, Netherlands" \
        --context "Free entry before 11pm" \
        --ticketing "https://tickets.nl/event" \
        --skip-deep-enrichment \
        --verbose
"""

import argparse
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
from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.ingestion.api.dependencies import CombinedConfig
from apps.enrichment.config import load_config
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def run_local_pipeline(
    image_path: str,
    user_url: str = None,
    location_hint: str = None,
    extra_context: str = None,
    ticketing_url: str = None,
    skip_deep_enrichment: bool = False,
    verbose: bool = False
):
    """
    Run full pipeline locally with verbose logging.
    
    @param image_path: Path to poster image
    @param user_url: Optional user-provided URL
    @param location_hint: Optional location hint
    @param extra_context: Optional extra context
    @param ticketing_url: Optional ticketing URL
    @param skip_deep_enrichment: Skip Stage 3 if True
    @param verbose: Enable verbose logging
    """
    if verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Validate image exists
    if not Path(image_path).exists():
        logger.error(f"❌ Image not found: {image_path}")
        return 1
    
    logger.info("=" * 60)
    logger.info("LOCAL PIPELINE - Full 3-Stage Processing")
    logger.info("=" * 60)
    
    try:
        # Initialize database pool
        logger.info("🔌 Connecting to database...")
        db_pool = await get_database_pool()
        logger.info("✅ Database connected")
        
        # Initialize Stage 1 processor
        config = CombinedConfig()
        processor = CombinedProcessor(db_pool=db_pool, config=config)
        
        # Stage 1: Ingestion
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 1: INGESTION")
        logger.info("=" * 60)
        logger.info("  - SSCD embedding extraction")
        logger.info("  - Duplicate detection")
        logger.info("  - QR code decoding (QReader only)")
        logger.info("  - Storage to local filesystem")
        logger.info("")
        
        metadata = {
            'user_provided_urls': user_url if user_url else None,  # Array format (can be multiple URLs)
            'location_hint': location_hint,
            'extra_context': extra_context,
            'ticketing_url': ticketing_url
        }
        
        result = await processor.process_image(image_path, metadata=metadata)
        
        if not result.accepted:
            logger.error(f"❌ Stage 1 rejected: {result.rejection_reason}")
            if result.is_duplicate:
                logger.info(f"   Duplicate poster_id: {result.duplicate_poster_id}")
                logger.info(f"   Existing event URL: {result.existing_event_url}")
            return 1
        
        logger.info(f"✅ Stage 1 complete: poster_id={result.poster_id}")
        if result.qr_url:
            logger.info(f"   QR detected: {result.qr_url}")
        
        # Stage 2: Pre-Enrichment
        logger.info("")
        logger.info("=" * 60)
        logger.info("STAGE 2: PRE-ENRICHMENT")
        logger.info("=" * 60)
        logger.info("  - Website scraping (Context Doc)")
        logger.info("  - Vision analysis (with Context Doc)")
        logger.info("  - Venue resolution (Google Places)")
        logger.info("  - Preview Card data generation")
        logger.info("")
        
        try:
            # Initialize Stage 2 processor
            enrichment_config = load_config()
            pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)
            
            # Process poster
            pre_result = await pre_enricher.process(result.poster_id)
            
            if not pre_result.success:
                logger.error(f"❌ Stage 2 failed: {pre_result.error}")
                return 1
            
            logger.info(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
            logger.info(f"   Entities found: {len(pre_result.vision_result.get('entities', []))}")
            logger.info(f"   Events found: {len(pre_result.vision_result.get('events', []))}")
            if pre_result.venue_data:
                logger.info(f"   Venue resolved: {pre_result.venue_data.get('name', 'Unknown')}")
            logger.info(f"   Context Doc: {len(pre_result.context_doc)} characters")
            
        except Exception as e:
            logger.error(f"❌ Stage 2 failed: {e}", exc_info=True)
            return 1
        
        # Stage 3: Deep Enrichment
        if not skip_deep_enrichment:
            logger.info("")
            logger.info("=" * 60)
            logger.info("STAGE 3: DEEP ENRICHMENT")
            logger.info("=" * 60)
            logger.info("  - Top 5 entity selection (by importance_score)")
            logger.info("  - Entity cache lookup")
            logger.info("  - Spotify enrichment (musical entities)")
            logger.info("  - Google CSE with geolocation")
            logger.info("  - Filler text filtering")
            logger.info("")
            
            try:
                from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
                
                deep_enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
                deep_result = await deep_enricher.process(result.poster_id)
                
                if not deep_result.success:
                    logger.error(f"❌ Stage 3 failed: {deep_result.error}")
                    return 1
                
                logger.info(f"✅ Stage 3 complete: {deep_result.entities_enriched} entities enriched")
                logger.info(f"   Cache hits: {deep_result.cache_hits}")
                logger.info(f"   Cache misses: {deep_result.cache_misses}")
                logger.info(f"   Processing time: {deep_result.processing_time:.2f}s")
                
            except Exception as e:
                logger.error(f"❌ Stage 3 failed: {e}", exc_info=True)
                return 1
        
        logger.info("")
        logger.info("=" * 60)
        logger.info("PIPELINE COMPLETE")
        logger.info("=" * 60)
        logger.info(f"✅ Poster stored: {result.poster_id}")
        logger.info(f"   Processing time: {result.processing_time:.2f}s")
        
        return 0
        
    except Exception as e:
        logger.error(f"❌ Pipeline failed: {e}", exc_info=True)
        return 1
    
    finally:
        # Close database pool
        if 'db_pool' in locals():
            await db_pool.close()
            logger.info("🔌 Database connection closed")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Run full ingestion pipeline locally",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Basic usage
  python scripts/local_ingest.py poster.jpg

  # With metadata
  python scripts/local_ingest.py poster.jpg \\
      --url "https://venue.nl/event" \\
      --location "Utrecht, Netherlands" \\
      --context "Free entry before 11pm"

  # Skip deep enrichment
  python scripts/local_ingest.py poster.jpg --skip-deep-enrichment

  # Verbose logging
  python scripts/local_ingest.py poster.jpg --verbose
        """
    )
    
    parser.add_argument(
        'image_path',
        type=str,
        help='Path to poster image file'
    )
    
    parser.add_argument(
        '--url',
        dest='user_url',
        type=str,
        action='append',
        help='User-provided website URL (can be specified multiple times)'
    )
    
    parser.add_argument(
        '--location',
        dest='location_hint',
        type=str,
        help='Location hint for venue resolution'
    )
    
    parser.add_argument(
        '--context',
        dest='extra_context',
        type=str,
        help='Additional context about the event'
    )
    
    parser.add_argument(
        '--ticketing',
        dest='ticketing_url',
        type=str,
        help='Ticketing/purchase URL'
    )
    
    parser.add_argument(
        '--skip-deep-enrichment',
        action='store_true',
        help='Skip Stage 3 (deep enrichment)'
    )
    
    parser.add_argument(
        '--verbose',
        '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Run async pipeline
    exit_code = asyncio.run(run_local_pipeline(
        image_path=args.image_path,
        user_url=args.user_url,
        location_hint=args.location_hint,
        extra_context=args.extra_context,
        ticketing_url=args.ticketing_url,
        skip_deep_enrichment=args.skip_deep_enrichment,
        verbose=args.verbose
    ))
    
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
