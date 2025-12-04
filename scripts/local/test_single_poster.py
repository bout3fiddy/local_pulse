#!/usr/bin/env python3
"""
Test Single Poster: Vision + Enrichment + Consolidation

Purpose:
    Run vision extraction + entity enrichment + consolidation for a single poster.
    Skips vision extraction if vision data already exists in database (saves cost/time).

Usage:
    poetry run python scripts/local/test_single_poster.py --poster-id <uuid>
    poetry run python scripts/local/test_single_poster.py --image <path/to/image.jpg>
    poetry run python scripts/local/test_single_poster.py --image <path> --force-vision
"""

import argparse
import asyncio
import asyncpg
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def check_vision_exists(db_pool: asyncpg.Pool, poster_id: str) -> bool:
    """Check if vision analysis already exists for poster."""
    async with db_pool.acquire() as conn:
        vision_exists = await conn.fetchval(
            "SELECT poster_id FROM vision_analysis WHERE poster_id = $1",
            poster_id
        )
        return vision_exists is not None


async def run_vision_stage(
    db_pool: asyncpg.Pool,
    image_path: str,
    bypass_duplicate_detection: bool = False
) -> Optional[str]:
    """Run Stage 1: Detection + Vision Analysis."""
    logger.info("🚀 Running vision extraction pipeline...")
    
    from apps.ingestion.core.combined_processor import CombinedProcessor
    from dataclasses import dataclass
    
    # Set similarity threshold: 1.1 is impossible to match (similarity is 0-1.0)
    similarity_threshold_value = 1.1 if bypass_duplicate_detection else 0.90
    
    @dataclass
    class CombinedConfig:
        database_url: str = ""
        vision_model: str = os.getenv("MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025")
        vision_api_key: str = os.getenv("OPENROUTER_API_KEY")
        moondream_api_key: str = os.getenv("MOONDREAM_API_KEY")
        storage_dir: str = "storage/posters"
        similarity_threshold: float = similarity_threshold_value
        batch_size: int = 40
        gcs_bucket: str = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
    
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    config = CombinedConfig(database_url=database_url)
    
    processor = CombinedProcessor(db_pool=db_pool, config=config)
    
    start_time = time.time()
    result = await processor.process_image(image_path)
    processing_time = time.time() - start_time
    
    if not result.accepted:
        logger.error(f"❌ Vision extraction failed: {result.rejection_reason}")
        return None
    
    poster_id = result.poster_id
    
    logger.info(f"✅ Vision extraction complete ({processing_time:.2f}s)")
    logger.info(f"   Poster ID: {poster_id}")
    logger.info(f"   QR URL: {result.qr_url or 'None'}")
    logger.info("")
    
    return poster_id


async def run_enrichment_stage(
    db_pool: asyncpg.Pool,
    poster_id: str
) -> tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """Run Stage 2: Entity Enrichment + Consolidation."""
    logger.info("🚀 Running enrichment + consolidation pipeline...")
    
    from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
    
    enricher = EnrichmentWithVision(db_pool)
    
    start_time = time.time()
    success, enrichment_data, error = await enricher.enrich_poster(poster_id)
    
    if not success:
        logger.error(f"❌ Enrichment failed: {error}")
        return False, None, error
    
    logger.info("💾 Storing enrichment results...")
    await enricher.store_enrichment_results(poster_id, enrichment_data)
    
    processing_time = time.time() - start_time
    
    logger.info(f"✅ Enrichment complete ({processing_time:.2f}s)")
    logger.info(f"   Entities enriched: {len(enrichment_data.get('entities', []))}")
    logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
    logger.info(f"   Total API calls: {enrichment_data.get('total_api_calls', 0)}")
    logger.info("")
    
    return True, enrichment_data, None


async def test_single_poster(
    poster_id: Optional[str] = None,
    image_path: Optional[str] = None,
    force_vision: bool = False
) -> bool:
    """Test single poster: Vision + Enrichment + Consolidation."""
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info("=" * 80)
    logger.info("SINGLE POSTER TEST: VISION + ENRICHMENT + CONSOLIDATION")
    logger.info("=" * 80)
    logger.info("")
    
    if poster_id:
        logger.info(f"📋 Poster ID: {poster_id}")
    elif image_path:
        logger.info(f"📸 Image: {image_path}")
    else:
        logger.error("❌ Must provide either --poster-id or --image")
        return False
    
    logger.info(f"📊 Database: {database_url.split('@')[1]}")
    if force_vision:
        logger.info("⚠️  Force vision: Enabled (will re-run vision even if exists)")
    logger.info("")
    
    if image_path and not Path(image_path).exists():
        logger.error(f"❌ Image not found: {image_path}")
        return False
    
    db_pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        command_timeout=60
    )
    
    try:
        async with db_pool.acquire() as conn:
            version = await conn.fetchval('SELECT version()')
            logger.info(f"✅ Database connected: {version.split()[0:2]}")
        logger.info("")
        
        logger.info("=" * 80)
        logger.info("STAGE 1: VISION EXTRACTION")
        logger.info("=" * 80)
        logger.info("")
        
        vision_skipped = False
        vision_time = 0.0
        final_poster_id = poster_id
        
        if image_path:
            vision_start = time.time()
            
            if force_vision:
                logger.info("🔄 Force vision enabled: Processing image...")
                vision_result = await run_vision_stage(db_pool, image_path, bypass_duplicate_detection=True)
            else:
                logger.info("📸 Processing image...")
                vision_result = await run_vision_stage(db_pool, image_path, bypass_duplicate_detection=False)
            
            vision_time = time.time() - vision_start
            
            if not vision_result:
                logger.error("❌ Failed to process image")
                return False
            
            final_poster_id = vision_result
            
            vision_exists = await check_vision_exists(db_pool, final_poster_id)
            if not vision_exists:
                logger.error("❌ Vision processing failed to create data")
                return False
            
            logger.info("✅ Vision extraction completed during image processing")
            logger.info("")
            
        elif poster_id:
            vision_exists = await check_vision_exists(db_pool, poster_id)
            
            if not vision_exists:
                logger.error("❌ Vision data not found for provided poster_id")
                logger.error("   Provide --image <path> to run vision extraction first")
                return False
            
            if force_vision:
                logger.error("❌ Cannot force vision re-run with --poster-id only")
                logger.error("   Provide --image <path> to re-run vision extraction")
                return False
            
            logger.info("✅ Vision data already exists - skipping extraction")
            vision_skipped = True
            logger.info("")
        
        async with db_pool.acquire() as conn:
            poster = await conn.fetchrow(
                "SELECT poster_id, status FROM posters WHERE poster_id = $1",
                final_poster_id
            )
            
            if not poster:
                logger.error(f"❌ Poster {final_poster_id} not found in database")
                return False
            
            logger.info(f"✅ Found poster with status: {poster['status']}")
            logger.info("")
        
        logger.info("=" * 80)
        logger.info("STAGE 2: ENTITY ENRICHMENT + CONSOLIDATION")
        logger.info("=" * 80)
        logger.info("")
        
        enrichment_start = time.time()
        success, enrichment_data, error = await run_enrichment_stage(db_pool, final_poster_id)
        enrichment_time = time.time() - enrichment_start
        
        if not success:
            return False
        
        logger.info("=" * 80)
        logger.info("✅ SINGLE POSTER TEST COMPLETE!")
        logger.info("=" * 80)
        logger.info("")
        
        logger.info("Timing Breakdown:")
        if vision_skipped:
            logger.info(f"   Vision: SKIPPED")
        else:
            logger.info(f"   Vision: {vision_time:.2f}s")
        logger.info(f"   Enrichment: {enrichment_time:.2f}s")
        logger.info(f"   Total: {vision_time + enrichment_time:.2f}s")
        logger.info("")
        
        logger.info("Results:")
        logger.info(f"   Poster ID: {final_poster_id}")
        logger.info(f"   Entities enriched: {len(enrichment_data.get('entities', []))}")
        logger.info(f"   Events: {len(enrichment_data.get('events', []))}")
        logger.info(f"   Total API calls: {enrichment_data.get('total_api_calls', 0)}")
        logger.info("")
        
        # Save enrichment details to file
        entities = enrichment_data.get('entities', [])
        if entities:
            # Create outputs directory structure: outputs/hot_query_test/<poster_id>/
            outputs_dir = Path(__file__).parent.parent.parent / "outputs" / "hot_query_test" / final_poster_id
            outputs_dir.mkdir(parents=True, exist_ok=True)
            
            # Create timestamped filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"enrichment_{timestamp}.json"
            output_path = outputs_dir / filename
            
            # Prepare enrichment data for output
            output_data = {
                "poster_id": final_poster_id,
                "timestamp": datetime.now().isoformat(),
                "entities": []
            }
            
            for entity in entities:
                # Extract raw Google CSE results from raw_results
                raw_results = entity.get('raw_results', {})
                raw_google_cse = raw_results.get('google_cse', {}) if raw_results else {}
                
                entity_output = {
                    "name": entity.get('name', 'Unknown'),
                    "entity_type": entity.get('entity_type', 'Unknown'),
                    "is_relevant": entity.get('is_relevant', True),
                    "description": entity.get('description', ''),
                    "search_query": entity.get('search_query', ''),
                    "consolidation_confidence": entity.get('consolidation_confidence'),
                    "rejection_reason": entity.get('rejection_reason'),
                    "raw_google_cse": raw_google_cse,  # Raw Google CSE results
                    "enrichment": {
                        "social_media": entity.get('social_media', {}),
                        "spotify": entity.get('spotify', {}),
                        "google_places": entity.get('google_places', {})
                    }
                }
                output_data["entities"].append(entity_output)
            
            # Also include events and summary
            output_data["events"] = enrichment_data.get('events', [])
            output_data["summary"] = {
                "total_entities": len(entities),
                "total_api_calls": enrichment_data.get('total_api_calls', 0),
                "enrichment_time": enrichment_time
            }
            
            # Write to file
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False)
            
            logger.info("=" * 80)
            logger.info("ENRICHMENT DETAILS SAVED")
            logger.info("=" * 80)
            logger.info("")
            logger.info(f"Output directory: {outputs_dir}")
            logger.info(f"Output file: {filename}")
            logger.info(f"Entities saved: {len(entities)}")
            logger.info("")
            
            # Show summary
            logger.info("Enriched Entities Summary:")
            for entity in entities:
                name = entity.get('name', 'Unknown')
                entity_type = entity.get('entity_type', 'Unknown')
                is_relevant = entity.get('is_relevant', True)
                has_social = bool(entity.get('social_media', {}).get('instagram') or 
                                 entity.get('social_media', {}).get('website'))
                
                status = "✅" if is_relevant else "❌"
                social_icon = "🔗" if has_social else ""
                
                logger.info(f"   {status} {name} ({entity_type}) {social_icon}")
            logger.info("")
        
        logger.info("View results:")
        logger.info(f"   http://localhost:8000/event/{final_poster_id}")
        logger.info("")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Test failed: {e}", exc_info=True)
        return False
        
    finally:
        await db_pool.close()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Test single poster: Vision + Enrichment + Consolidation")
    
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--poster-id', type=str, help='Poster UUID')
    group.add_argument('--image', type=str, help='Path to poster image file')
    
    parser.add_argument('--force-vision', action='store_true', help='Force vision extraction (requires --image)')
    
    args = parser.parse_args()
    
    if args.force_vision and args.poster_id and not args.image:
        parser.error("--force-vision requires --image path")
    
    success = await test_single_poster(
        poster_id=args.poster_id,
        image_path=args.image,
        force_vision=args.force_vision
    )
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

