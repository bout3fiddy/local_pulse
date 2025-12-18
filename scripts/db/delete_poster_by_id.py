#!/usr/bin/env python3
"""
Delete poster and all related data by poster_id.

Usage:
    python scripts/db/delete_poster_by_id.py <poster_id>
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
import asyncpg

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)


async def delete_poster_by_id(poster_id: str):
    """Delete poster and all related data by poster_id."""
    
    # Prioritize Supabase for production, fallback to local
    database_url = (os.getenv('SUPABASE_DATABASE_URL') or 
                    os.getenv('DATABASE_URL_LOCAL') or 
                    os.getenv('DATABASE_URL'))
    if not database_url:
        logger.error("DATABASE_URL or DATABASE_URL_LOCAL environment variable not found")
        return False
    
    try:
        logger.info(f"Connecting to database...")
        # Disable statement cache for pgbouncer compatibility (Supabase uses pgbouncer)
        conn = await asyncpg.connect(database_url, statement_cache_size=0)
        
        try:
            # Check if poster exists
            poster = await conn.fetchrow(
                "SELECT poster_id, file_path FROM posters WHERE poster_id = $1",
                poster_id
            )
            
            if not poster:
                logger.error(f"Poster not found with poster_id: {poster_id}")
                return False
            
            logger.info(f"Found poster: {poster['poster_id']}")
            logger.info(f"File path: {poster['file_path']}")
            
            # Count what will be deleted
            entities_count = await conn.fetchval(
                "SELECT COUNT(*) FROM entities WHERE poster_id = $1",
                poster_id
            )
            events_count = await conn.fetchval(
                "SELECT COUNT(*) FROM events WHERE poster_id = $1",
                poster_id
            )
            vision_count = await conn.fetchval(
                "SELECT COUNT(*) FROM vision_analysis WHERE poster_id = $1",
                poster_id
            )
            
            logger.info(f"Will delete: {entities_count} entities, {events_count} events, {vision_count} vision_analysis records")
            
            # Delete related data (order matters due to foreign keys)
            # Note: This cascades to all related tables:
            # - entities: All entities extracted from this poster
            # - events: All events extracted from this poster
            # - vision_analysis: Vision analysis results
            # When poster is re-ingested, entities and events will be re-created in pre-enrichment stage
            logger.info("Deleting entities...")
            await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
            
            logger.info("Deleting events...")
            await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
            
            logger.info("Deleting vision_analysis...")
            await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
            
            logger.info("Deleting poster...")
            await conn.execute("DELETE FROM posters WHERE poster_id = $1", poster_id)
            
            logger.info(f"✅ Successfully deleted poster {poster_id} and all enrichment data")
            logger.info("")
            logger.info("NOTE: When re-ingesting this poster:")
            logger.info("  - Entities will be re-extracted in Stage 2 (pre-enrichment)")
            logger.info("  - Entities will be stored to database in Stage 3 (deep enrichment)")
            logger.info("  - If --skip-deep-enrichment is used, entities won't be stored (only venue will be)")
            return True
                
        finally:
            await conn.close()
            logger.info("Database connection closed")
            
    except Exception as e:
        logger.error(f"❌ Deletion failed: {e}", exc_info=True)
        return False


async def main():
    """Main execution function."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/db/delete_poster_by_id.py <poster_id>")
        sys.exit(1)
    
    poster_id = sys.argv[1]
    
    print(f"🗑️  Deleting poster: {poster_id}")
    print("=" * 50)
    
    success = await delete_poster_by_id(poster_id)
    
    if success:
        print("\n✅ Poster deletion completed successfully!")
        return 0
    else:
        print("\n❌ Poster deletion failed")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
