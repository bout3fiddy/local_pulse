"""
Re-Enrich Specific Poster

Purpose:
    Re-run enrichment on a specific poster to populate missing event data.
    Useful when enrichment logic has been updated and you want to reprocess
    existing posters.
    
Usage:
    poetry run python scripts/reenrich_poster.py --file-pattern "8257"
    poetry run python scripts/reenrich_poster.py --poster-id <UUID>
"""

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime

import asyncpg
from dotenv import load_dotenv

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


async def reenrich_poster(poster_id: str = None, file_pattern: str = None):
    """
    Re-enrich a specific poster.
    
    @param poster_id: Poster UUID to re-enrich
    @type poster_id: Optional[str]
    @param file_pattern: File path pattern to match (e.g., "8257")
    @type file_pattern: Optional[str]
    """
    # Connect to database
    db_url = os.getenv('DATABASE_URL')
    if not db_url:
        logger.error("❌ DATABASE_URL not set")
        return
    
    pool = await asyncpg.create_pool(db_url, min_size=1, max_size=2)
    
    try:
        # Find poster
        async with pool.acquire() as conn:
            if poster_id:
                poster = await conn.fetchrow(
                    'SELECT poster_id, file_path, status FROM posters WHERE poster_id = $1',
                    poster_id
                )
            elif file_pattern:
                poster = await conn.fetchrow(
                    'SELECT poster_id, file_path, status FROM posters WHERE file_path LIKE $1 LIMIT 1',
                    f'%{file_pattern}%'
                )
            else:
                logger.error("❌ Must provide either --poster-id or --file-pattern")
                return
            
            if not poster:
                logger.error(f"❌ Poster not found")
                return
            
            logger.info(f"📋 Found poster:")
            logger.info(f"   Poster ID: {poster['poster_id']}")
            logger.info(f"   File: {poster['file_path']}")
            logger.info(f"   Status: {poster['status']}")
            
            # Check if vision data exists
            vision_data = await conn.fetchrow(
                'SELECT poster_text, website_content FROM vision_analysis WHERE poster_id = $1',
                poster['poster_id']
            )
            
            if not vision_data:
                logger.error(f"❌ No vision data found - run detection+vision first")
                return
            
            logger.info(f"✅ Vision data exists")
            logger.info(f"   Website content: {len(vision_data['website_content'] or '')} chars")
            
            # Delete existing enrichment data
            logger.info(f"🗑️  Deleting existing enrichment data...")
            await conn.execute('DELETE FROM entities WHERE poster_id = $1', poster['poster_id'])
            await conn.execute('DELETE FROM events WHERE poster_id = $1', poster['poster_id'])
            
            # Reset poster status
            await conn.execute(
                'UPDATE posters SET status = $1, enriched_at = NULL WHERE poster_id = $2',
                'pending_enrichment',
                poster['poster_id']
            )
            
            logger.info(f"✅ Reset poster to pending_enrichment")
        
        # Run enrichment
        logger.info(f"\n🚀 Starting enrichment...")
        from apps.enrichment.enrichment.enrichment_with_vision import EnrichmentWithVision
        
        enrichment = EnrichmentWithVision(pool)
        success, enrichment_data, error_msg = await enrichment.enrich_poster(str(poster['poster_id']))
        
        if not success:
            logger.error(f"❌ Enrichment failed: {error_msg}")
            return
        
        logger.info(f"✅ Enrichment complete")
        
        # Store results
        logger.info(f"💾 Storing results...")
        store_success = await enrichment.store_enrichment_results(
            str(poster['poster_id']),
            enrichment_data
        )
        
        if not store_success:
            logger.error(f"❌ Failed to store results")
            return
        
        logger.info(f"✅ Results stored")
        
        # Show event data
        async with pool.acquire() as conn:
            event = await conn.fetchrow(
                'SELECT * FROM events WHERE poster_id = $1',
                poster['poster_id']
            )
            
            if event:
                logger.info(f"\n📅 Event data:")
                logger.info(f"   Title: {event['title']}")
                logger.info(f"   event_datetime: {event['event_datetime']}")
                logger.info(f"   event_datetimes: {event['event_datetimes']}")
                logger.info(f"   schedule: {event['schedule']}")
                logger.info(f"   location: {event['location']}")
                logger.info(f"   pricing: {event['pricing']}")
                logger.info(f"   description: {event['description'][:200]}...")
            else:
                logger.warning(f"⚠️  No event created")
    
    finally:
        await pool.close()


async def main():
    parser = argparse.ArgumentParser(description='Re-enrich a specific poster')
    parser.add_argument('--poster-id', help='Poster UUID')
    parser.add_argument('--file-pattern', help='File path pattern (e.g., "8257")')
    args = parser.parse_args()
    
    await reenrich_poster(poster_id=args.poster_id, file_pattern=args.file_pattern)


if __name__ == '__main__':
    asyncio.run(main())

