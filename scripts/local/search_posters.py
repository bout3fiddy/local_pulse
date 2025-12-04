#!/usr/bin/env python3
"""
Search for poster IDs matching a query string.

Usage:
    poetry run python scripts/local/search_posters.py "NO PUSSY" "dbstudio" "grrrl"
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


async def search_posters(search_terms: list[str]):
    """Search for posters matching search terms."""
    database_url = os.getenv('DATABASE_URL_LOCAL', 'postgresql://swadhinnanda@localhost:5432/de_onderbuik_db')
    
    logger.info("=" * 80)
    logger.info("SEARCHING POSTERS")
    logger.info("=" * 80)
    logger.info("")
    logger.info(f"📊 Database: {database_url.split('@')[1]}")
    logger.info(f"🔍 Search terms: {', '.join(search_terms)}")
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
            # Build search query - check poster_text, file_path, and event titles
            conditions = []
            params = []
            param_idx = 1
            
            for term in search_terms:
                conditions.append(f"""
                    (p.poster_text ILIKE ${param_idx} OR 
                     p.file_path ILIKE ${param_idx} OR
                     e.title ILIKE ${param_idx})
                """)
                params.append(f"%{term}%")
                param_idx += 1
            
            where_clause = " OR ".join(conditions)
            
            query = f"""
                SELECT DISTINCT
                    p.poster_id,
                    p.status,
                    p.file_path,
                    p.poster_text,
                    p.processing_date,
                    e.title as event_title,
                    v.event_type
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE {where_clause}
                ORDER BY p.processing_date DESC
                LIMIT 10
            """
            
            results = await conn.fetch(query, *params)
            
            if results:
                logger.info(f"✅ Found {len(results)} matching posters:")
                logger.info("")
                for r in results:
                    logger.info(f"   📋 {r['poster_id']}")
                    logger.info(f"      Status: {r['status']}")
                    logger.info(f"      Event Title: {r['event_title'] or 'N/A'}")
                    logger.info(f"      Event Type: {r['event_type'] or 'N/A'}")
                    logger.info(f"      File: {r['file_path']}")
                    if r['poster_text']:
                        preview = r['poster_text'][:100] + "..." if len(r['poster_text']) > 100 else r['poster_text']
                        logger.info(f"      Text: {preview}")
                    logger.info("")
                    logger.info(f"      To download: poetry run python scripts/local/download_poster.py {r['poster_id']}")
                    logger.info("")
            else:
                logger.warning("⚠️  No matching posters found")
                logger.info("")
                logger.info("Trying to list recent posters...")
                
                # Fallback: show recent posters
                recent = await conn.fetch("""
                    SELECT poster_id, status, file_path, poster_text
                    FROM posters
                    ORDER BY processing_date DESC
                    LIMIT 5
                """)
                
                if recent:
                    logger.info(f"📋 Recent posters ({len(recent)}):")
                    for r in recent:
                        logger.info(f"   • {r['poster_id']}")
                        logger.info(f"     File: {r['file_path']}")
        
    except Exception as e:
        logger.error(f"❌ Failed to search posters: {e}", exc_info=True)
        return False
        
    finally:
        await db_pool.close()
    
    return True


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/search_posters.py <term1> [term2] ...")
        logger.error("")
        logger.error("Example:")
        logger.error('   poetry run python scripts/local/search_posters.py "NO PUSSY" "dbstudio"')
        return 1
    
    search_terms = sys.argv[1:]
    success = await search_posters(search_terms)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

