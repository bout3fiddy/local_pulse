#!/usr/bin/env python3
"""
Delete duplicate events by finding them via event slugs/titles.

Usage:
    python scripts/db/delete_duplicate_events.py
"""

import asyncio
import logging
import os
import sys
import re
from pathlib import Path
from typing import Optional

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


def create_slug(text: str, max_length: int = 50) -> str:
    """Create URL-friendly slug from text (matches frontend implementation)."""
    import unicodedata
    if not text:
        return ""
    text = unicodedata.normalize('NFKD', text)
    text = text.encode('ascii', 'ignore').decode('ascii').lower()
    text = re.sub(r'[\s_]+', '-', text)
    text = re.sub(r'[^a-z0-9\-]', '', text)
    text = re.sub(r'-+', '-', text)
    text = text.strip('-')
    
    if len(text) > max_length:
        text = text[:max_length].rstrip('-')
    
    return text


async def extract_city_from_google_places(google_places_data) -> Optional[str]:
    """Extract city from Google Places JSON data."""
    import json
    if not google_places_data:
        return None
    
    if isinstance(google_places_data, str):
        google_places = json.loads(google_places_data)
    else:
        google_places = google_places_data
    
    # Try addressComponents (new API format)
    address_components = google_places.get('addressComponents', [])
    for component in address_components:
        if 'locality' in component.get('types', []):
            return component.get('longText') or component.get('longName') or component.get('shortText') or component.get('shortName')
    
    # Try address_components (old format)
    address_components_old = google_places.get('address_components', [])
    for component in address_components_old:
        if 'locality' in component.get('types', []):
            return component.get('long_name') or component.get('short_name')
    
    return None


async def find_poster_by_title_and_city(title_pattern: str, city: str, conn) -> Optional[str]:
    """
    Find poster_id by event title pattern and city.
    
    City is extracted from venue entity's google_places data.
    
    @param title_pattern: Event title pattern to match (case-insensitive)
    @type title_pattern: str
    @param city: City name (e.g., "Amsterdam")
    @type city: str
    @param conn: Database connection
    @return: Poster ID or None
    @rtype: Optional[str]
    """
    query = """
        SELECT e.poster_id, e.title, ent.google_places::text as venue_places
        FROM events e
        JOIN posters p ON e.poster_id = p.poster_id
        LEFT JOIN entities ent ON e.poster_id = ent.poster_id 
            AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
            AND ent.google_places IS NOT NULL
        WHERE LOWER(e.title) LIKE LOWER($1)
        ORDER BY ent.confidence DESC NULLS LAST
        LIMIT 10
    """
    
    rows = await conn.fetch(query, f"%{title_pattern}%")
    
    for row in rows:
        venue_city = None
        if row['venue_places']:
            venue_city = await extract_city_from_google_places(row['venue_places'])
        
        if venue_city and venue_city.lower() == city.lower():
            logger.info(f"  Found: {row['title']} (city: {venue_city})")
            return str(row['poster_id'])
    
    return None


async def delete_poster_by_id(poster_id: str, conn) -> bool:
    """Delete poster and all related data."""
    try:
        # Check if poster exists
        poster = await conn.fetchrow(
            "SELECT poster_id, file_path FROM posters WHERE poster_id = $1",
            poster_id
        )
        
        if not poster:
            logger.warning(f"Poster not found: {poster_id}")
            return False
        
        logger.info(f"Deleting poster: {poster_id}")
        logger.info(f"  File path: {poster['file_path']}")
        
        # Delete related data
        await conn.execute("DELETE FROM api_call_metrics WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM poster_costs WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM posters WHERE poster_id = $1", poster_id)
        
        logger.info(f"✅ Deleted poster {poster_id}")
        return True
        
    except Exception as e:
        logger.error(f"❌ Failed to delete poster {poster_id}: {e}")
        return False


async def main():
    """Main execution function."""
    database_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    if not database_url:
        logger.error("DATABASE_URL or DATABASE_URL_LOCAL environment variable not found")
        logger.error("")
        logger.error("For PRODUCTION database:")
        logger.error("  1. Start Cloud SQL Proxy:")
        logger.error("     cloud-sql-proxy localpulse-469114:europe-west1:de-onderbuik-db --port 5433")
        logger.error("  2. Set DATABASE_URL to production connection string")
        logger.error("")
        sys.exit(1)
    
    # Warn if using local database
    if 'localhost' in database_url or '127.0.0.1' in database_url:
        logger.warning("⚠️  Using LOCAL database connection")
        logger.warning("   If duplicates are on localpulse.nl, you need PRODUCTION database!")
        logger.warning("")
        response = input("Continue with local database? (y/n): ")
        if response.lower() != 'y':
            logger.info("Cancelled")
            sys.exit(0)
    
    # Duplicates to delete (title_pattern, city)
    # These match the ones to DELETE (not keep)
    duplicates_to_delete = [
        ("Crafty Christmas Shop", "Amsterdam"),  # Delete this, keep "Crafty Christmas Workshops"
        ("Dutch Practice", "Amsterdam"),  # Delete this, keep "Taalcafe"
    ]
    
    # UUID-based URL (poster_id directly)
    uuid_to_delete = "028ad102-1bbc-47a4-9d57-3f6865c32b6e"
    
    logger.info("=" * 60)
    logger.info("Deleting Duplicate Events")
    logger.info("=" * 60)
    logger.info("")
    logger.info("Will DELETE:")
    logger.info("  1. Crafty Christmas Shop at De Sering (Amsterdam)")
    logger.info("  2. Dutch Practice at De Sering (Amsterdam)")
    logger.info("  3. Poster with UUID: 028ad102-1bbc-47a4-9d57-3f6865c32b6e")
    logger.info("")
    logger.info("Will KEEP:")
    logger.info("  - Crafty Christmas Workshops at De Sering")
    logger.info("  - Taalcafe at De Sering")
    logger.info("  - Kerstmarkt & Party at Kapitaal Utrecht")
    logger.info("")
    
    try:
        conn = await asyncpg.connect(database_url)
        
        try:
            deleted_count = 0
            
            # Delete by title pattern
            for title_pattern, city in duplicates_to_delete:
                logger.info(f"Looking for: '{title_pattern}' in {city}")
                poster_id = await find_poster_by_title_and_city(title_pattern, city, conn)
                
                if poster_id:
                    if await delete_poster_by_id(poster_id, conn):
                        deleted_count += 1
                else:
                    logger.warning(f"  ⚠️  Not found: '{title_pattern}' in {city}")
            
            # Delete by UUID
            logger.info(f"Looking for UUID: {uuid_to_delete}")
            if await delete_poster_by_id(uuid_to_delete, conn):
                deleted_count += 1
            
            logger.info("")
            logger.info("=" * 60)
            logger.info(f"✅ Deleted {deleted_count} duplicate poster(s)")
            logger.info("=" * 60)
            
        finally:
            await conn.close()
            
    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)










