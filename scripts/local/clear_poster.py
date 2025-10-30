#!/usr/bin/env python3
"""
Clear specific poster from local database.

Purpose:
    Removes all data for a specific poster_id from local database tables.
    Useful for clean re-testing of enrichment pipeline.

Usage:
    poetry run python scripts/local/clear_poster.py <poster_id>
    poetry run python scripts/local/clear_poster.py --all  # Clear all posters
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


async def clear_poster(poster_id: str):
    """
    Clear specific poster from local database.
    
    @param poster_id: Poster UUID to clear
    @type poster_id: str
    """
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info(f"🧹 Clearing poster_id={poster_id} from local database...")
    
    try:
        pool = await asyncpg.create_pool(database_url, min_size=1, max_size=2)
        
        async with pool.acquire() as conn:
            # Check if poster exists
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM posters WHERE poster_id = $1)",
                poster_id
            )
            
            if not exists:
                logger.warning(f"⚠️  Poster {poster_id} not found in database")
                return False
            
            # Delete in order (respecting foreign keys)
            # First, get text_hash to clear any duplicates
            text_hash = await conn.fetchval(
                "SELECT text_hash FROM posters WHERE poster_id = $1",
                poster_id
            )
            
            entities_deleted = await conn.execute(
                "DELETE FROM entities WHERE poster_id = $1",
                poster_id
            )
            events_deleted = await conn.execute(
                "DELETE FROM events WHERE poster_id = $1",
                poster_id
            )
            vision_deleted = await conn.execute(
                "DELETE FROM vision_analysis WHERE poster_id = $1",
                poster_id
            )
            poster_deleted = await conn.execute(
                "DELETE FROM posters WHERE poster_id = $1",
                poster_id
            )
            
            # If text_hash exists, also clear any other posters with the same text_hash
            # (This handles cases where duplicate detection was bypassed)
            if text_hash:
                duplicate_posters = await conn.fetch(
                    "SELECT poster_id FROM posters WHERE text_hash = $1",
                    text_hash
                )
                if duplicate_posters:
                    for dup in duplicate_posters:
                        dup_id = dup['poster_id']
                        await conn.execute("DELETE FROM entities WHERE poster_id = $1", dup_id)
                        await conn.execute("DELETE FROM events WHERE poster_id = $1", dup_id)
                        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", dup_id)
                        await conn.execute("DELETE FROM posters WHERE poster_id = $1", dup_id)
                    logger.info(f"   Also cleared {len(duplicate_posters)} duplicate poster(s) with same text_hash")
            
            logger.info(f"✅ Cleared poster data:")
            logger.info(f"   Poster: {poster_deleted.split()[-1] if poster_deleted else '0'} rows")
            logger.info(f"   Entities: {entities_deleted.split()[-1] if entities_deleted else '0'} rows")
            logger.info(f"   Events: {events_deleted.split()[-1] if events_deleted else '0'} rows")
            logger.info(f"   Vision: {vision_deleted.split()[-1] if vision_deleted else '0'} rows")
        
        await pool.close()
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to clear poster: {e}", exc_info=True)
        return False


async def clear_all():
    """
    Clear ALL posters from local database.
    
    WARNING: This deletes everything!
    """
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.warning("⚠️  CLEARING ALL POSTERS FROM LOCAL DATABASE!")
    logger.info("🧹 Clearing all poster data...")
    
    try:
        pool = await asyncpg.create_pool(database_url, min_size=1, max_size=2)
        
        async with pool.acquire() as conn:
            # Truncate in order (respecting foreign keys)
            await conn.execute("TRUNCATE posters, entities, events, vision_analysis, enrichment_cache CASCADE")
            
            logger.info("✅ All poster data cleared")
        
        await pool.close()
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to clear database: {e}", exc_info=True)
        return False


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/clear_poster.py <poster_id>")
        logger.error("       poetry run python scripts/local/clear_poster.py --all")
        return 1
    
    arg = sys.argv[1]
    
    if arg == '--all':
        success = await clear_all()
    else:
        success = await clear_poster(arg)
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

