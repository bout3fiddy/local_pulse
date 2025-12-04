#!/usr/bin/env python3
"""
List available posters in local database for testing enrichment.

Usage:
    poetry run python scripts/local/list_posters.py
"""

import asyncio
import asyncpg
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


async def list_posters():
    """List posters in local database."""
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info("=" * 80)
    logger.info("LISTING POSTERS IN LOCAL DATABASE")
    logger.info("=" * 80)
    logger.info("")
    logger.info(f"📊 Database: {database_url.split('@')[1]}")
    logger.info("")
    
    # Initialize database connection
    db_pool = await asyncpg.create_pool(
        database_url,
        min_size=1,
        max_size=5,
        command_timeout=60
    )
    
    try:
        async with db_pool.acquire() as conn:
            # Get posters with vision analysis (ready for enrichment)
            ready_for_enrichment = await conn.fetch("""
                SELECT 
                    p.poster_id,
                    p.status,
                    p.file_path,
                    p.overall_theme,
                    v.event_type
                FROM posters p
                INNER JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status != 'enriched' OR p.status IS NULL
                ORDER BY p.processing_date DESC
                LIMIT 10
            """)
            
            if ready_for_enrichment:
                logger.info(f"✅ Found {len(ready_for_enrichment)} posters ready for enrichment:")
                logger.info("")
                for p in ready_for_enrichment:
                    status = p['status'] if p['status'] else 'NULL'
                    event_type = p['event_type'] if p['event_type'] else 'unknown'
                    theme = p['overall_theme'] if p['overall_theme'] else 'N/A'
                    logger.info(f"   📋 {p['poster_id']}")
                    logger.info(f"      Status: {status}")
                    logger.info(f"      Event Type: {event_type}")
                    logger.info(f"      Theme: {theme}")
                    logger.info(f"      File: {p['file_path']}")
                    logger.info("")
                    logger.info(f"      To enrich: poetry run python scripts/local/run_stage2.py {p['poster_id']}")
                    logger.info("")
            else:
                logger.warning("⚠️  No posters ready for enrichment found")
            
            # Get already enriched posters
            enriched = await conn.fetch("""
                SELECT 
                    p.poster_id,
                    p.status,
                    p.file_path,
                    p.overall_theme,
                    v.event_type,
                    p.enriched_at
                FROM posters p
                INNER JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'enriched'
                ORDER BY p.enriched_at DESC
                LIMIT 5
            """)
            
            if enriched:
                logger.info(f"✅ Found {len(enriched)} recently enriched posters:")
                logger.info("")
                for p in enriched:
                    event_type = p['event_type'] if p['event_type'] else 'unknown'
                    theme = p['overall_theme'] if p['overall_theme'] else 'N/A'
                    logger.info(f"   📋 {p['poster_id']}")
                    logger.info(f"      Event Type: {event_type}")
                    logger.info(f"      Theme: {theme}")
                    logger.info(f"      Enriched: {p['enriched_at']}")
                    logger.info(f"      File: {p['file_path']}")
                    logger.info("")
                    logger.info(f"      To re-enrich: poetry run python scripts/local/run_stage2.py {p['poster_id']}")
                    logger.info("")
            
            # Get total counts
            counts = await conn.fetchrow("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
                    COUNT(*) FILTER (WHERE status = 'pending_enrichment' OR status IS NULL) as pending
                FROM posters
            """)
            
            logger.info("=" * 80)
            logger.info(f"📊 Summary: {counts['total']} total, {counts['enriched']} enriched, {counts['pending']} pending")
            logger.info("=" * 80)
        
    except Exception as e:
        logger.error(f"❌ Failed to list posters: {e}", exc_info=True)
        return False
        
    finally:
        await db_pool.close()
    
    return True


async def main():
    """Main entry point."""
    success = await list_posters()
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

