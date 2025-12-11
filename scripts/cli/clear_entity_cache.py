#!/usr/bin/env python3
"""
Clear entity cache to force re-enrichment with Exa.

Usage:
    python scripts/clear_entity_cache.py
"""

import asyncio
import logging
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Load environment variables
load_dotenv()

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

from apps.ingestion.core.database import get_database_pool

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def clear_entity_cache():
    """Clear all entries from entity_cache table."""
    db_pool = await get_database_pool()
    try:
        async with db_pool.acquire() as conn:
            # Count entries before deletion
            count = await conn.fetchval("SELECT COUNT(*) FROM entity_cache")
            logger.info(f"📊 Found {count} cached entities")
            
            if count == 0:
                logger.info("✅ Cache is already empty")
                return
            
            # Delete all cache entries
            logger.info("🗑️  Clearing entity cache...")
            await conn.execute("DELETE FROM entity_cache")
            
            logger.info(f"✅ Cleared {count} cached entities")
            
    finally:
        await db_pool.close()
        logger.info("🔌 Database connection closed")


if __name__ == '__main__':
    asyncio.run(clear_entity_cache())
