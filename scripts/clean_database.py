#!/usr/bin/env python3
"""
Database Cleaner for Testing Enrichment Pipeline

Purpose:
    Cleans all data from database tables while preserving schema.
    Allows testing enrichment pipeline from clean state without --force.

Usage:
    poetry run python scripts/clean_database.py

What it does:
    - Deletes all entries from posters table
    - Deletes all entries from entities table  
    - Deletes all entries from events table
    - Deletes all entries from enrichment_cache table
    - Keeps schema intact for fresh testing
"""

import asyncio
import logging
import os
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv  # noqa: E402
import asyncpg  # noqa: E402

# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

async def clean_database():
    """Clean all data from database tables while preserving schema."""
    
    database_url = os.getenv('DATABASE_URL')
    if not database_url:
        logger.error("DATABASE_URL environment variable not found")
        return False
    
    try:
        logger.info("Connecting to database...")
        conn = await asyncpg.connect(database_url)
        
        try:
            # Clean tables in correct order (respecting foreign key constraints)
            logger.info("Cleaning enrichment_cache table...")
            result = await conn.execute('DELETE FROM enrichment_cache')
            cache_count = result.split()[1] if len(result.split()) > 1 else "0"
            logger.info(f"Deleted {cache_count} enrichment cache entries")
            
            logger.info("Cleaning entities table...")
            result = await conn.execute('DELETE FROM entities')
            entities_count = result.split()[1] if len(result.split()) > 1 else "0"
            logger.info(f"Deleted {entities_count} entities")
            
            logger.info("Cleaning events table...")
            result = await conn.execute('DELETE FROM events')
            events_count = result.split()[1] if len(result.split()) > 1 else "0"
            logger.info(f"Deleted {events_count} events")
            
            logger.info("Cleaning posters table...")
            result = await conn.execute('DELETE FROM posters')
            posters_count = result.split()[1] if len(result.split()) > 1 else "0"
            logger.info(f"Deleted {posters_count} posters")
            
            # Verify tables are empty
            logger.info("Verifying cleanup...")
            poster_count = await conn.fetchval('SELECT COUNT(*) FROM posters')
            entity_count = await conn.fetchval('SELECT COUNT(*) FROM entities')
            event_count = await conn.fetchval('SELECT COUNT(*) FROM events')
            cache_count = await conn.fetchval('SELECT COUNT(*) FROM enrichment_cache')
            
            logger.info(f"Final counts: {poster_count} posters, {entity_count} entities, {event_count} events, {cache_count} cache entries")
            
            if poster_count == 0 and entity_count == 0 and event_count == 0 and cache_count == 0:
                logger.info("✅ Database cleaned successfully - ready for fresh enrichment testing")
                return True
            else:
                logger.warning("⚠️ Some entries may not have been deleted")
                return False
                
        finally:
            await conn.close()
            logger.info("Database connection closed")
            
    except Exception as e:
        logger.error(f"❌ Database cleanup failed: {e}")
        return False

async def main():
    """Main execution function."""
    print("🧹 Database Cleaner for Enrichment Testing")
    print("=" * 50)
    
    # Confirm action
    print("This will delete ALL data from the database while keeping the schema.")
    print("Tables to be cleaned: posters, entities, events, enrichment_cache")
    print()
    
    confirm = input("Are you sure you want to proceed? (yes/no): ").strip().lower()
    if confirm not in ['yes', 'y']:
        print("❌ Operation cancelled")
        return 1
    
    print("\n🚀 Starting database cleanup...")
    success = await clean_database()
    
    if success:
        print("\n✅ Database cleanup completed successfully!")
        print("🎯 You can now test enrichment pipeline without --force:")
        print("   poetry run python -m de_onderbuik extract images/IMG_8257.jpg")
        return 0
    else:
        print("\n❌ Database cleanup failed")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
