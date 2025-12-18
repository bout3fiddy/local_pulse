#!/usr/bin/env python3
"""
Delete event and poster by slug URL.

Usage:
    python scripts/db/delete_event_by_slug.py "utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"
    python scripts/db/delete_event_by_slug.py "http://localhost:8000/#utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"
"""

import asyncio
import logging
import os
import sys
import re
import unicodedata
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
    """
    Create URL-friendly slug from text (matches frontend implementation).
    
    @type text: str
    @param text: Text to convert to slug
    
    @type max_length: int
    @param max_length: Maximum length of slug (default: 50)
    
    @rtype: str
    @return: URL-friendly slug
    """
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


def extract_city_from_google_places(google_places_data) -> Optional[str]:
    """
    Extract city from Google Places JSON data.
    
    @type google_places_data: str or dict
    @param google_places_data: Google Places data
    
    @rtype: Optional[str]
    @return: City name or None
    """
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


def parse_slug_from_url(url_or_slug: str) -> tuple[Optional[str], str]:
    """
    Parse city slug and event slug from URL or slug string.
    
    Handles formats:
    - Full URL: "http://localhost:8000/#utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"
    - Hash URL: "#utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"
    - Slug: "utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"
    
    @type url_or_slug: str
    @param url_or_slug: URL or slug string
    
    @rtype: tuple[Optional[str], str]
    @return: (city_slug, event_slug) or (None, full_slug) if city not found
    """
    # Remove URL parts if present
    slug = url_or_slug
    if '#' in slug:
        slug = slug.split('#')[1]
    if '/' in slug:
        # Extract last part after last /
        slug = slug.split('/')[-1]
    
    # Remove trailing slash
    slug = slug.rstrip('/')
    
    # Split by first dash to separate city and event slug
    # Format: "city-event-slug-posterid-counter"
    parts = slug.split('-')
    
    if len(parts) < 2:
        # No city prefix, return as-is
        return None, slug
    
    # Try to find city slug (usually first part)
    # Common city names: amsterdam, utrecht, rotterdam, etc.
    city_slug = parts[0]
    
    # Event slug is everything after city
    event_slug = '-'.join(parts[1:])
    
    return city_slug, event_slug


async def find_poster_by_slug(city_slug: Optional[str], event_slug: str, conn) -> Optional[str]:
    """
    Find poster_id by city and event slug.
    
    @type city_slug: Optional[str]
    @param city_slug: City slug (e.g., "utrecht")
    
    @type event_slug: str
    @param event_slug: Event slug (e.g., "de-grote-nijverheid-kunstveiling-0b9c40ac-2")
    
    @type conn: asyncpg.Connection
    @param conn: Database connection
    
    @rtype: Optional[str]
    @return: Poster ID or None if not found
    """
    # Check if event_slug contains a poster_id suffix (for collision resolution)
    # Format: "event-slug-12345678" or "event-slug-12345678-1" where 12345678 is first 8 chars of poster_id
    poster_id_from_slug = None
    base_event_slug = event_slug
    
    if '-' in event_slug:
        parts = event_slug.split('-')
        
        # Check if last part is a counter (numeric) - indicates format: "base-slug-posterid-counter"
        if len(parts) >= 3 and parts[-1].isdigit():
            # Format: "base-slug-posterid-counter"
            # Check if second-to-last part is 8-char hex (poster_id suffix)
            poster_suffix_candidate = parts[-2]
            if len(poster_suffix_candidate) == 8 and all(c in '0123456789abcdef' for c in poster_suffix_candidate.lower()):
                poster_id_from_slug = poster_suffix_candidate
                base_event_slug = '-'.join(parts[:-2])  # Everything before posterid-counter
        elif len(parts) >= 2:
            # Format: "base-slug-posterid" (no counter)
            # Check if last part is 8-char hex (poster_id suffix)
            last_part = parts[-1]
            if len(last_part) == 8 and all(c in '0123456789abcdef' for c in last_part.lower()):
                poster_id_from_slug = last_part
                base_event_slug = '-'.join(parts[:-1])  # Everything before posterid
    
    # Query to find matching poster
    query = """
        SELECT 
            p.poster_id, 
            e.title,
            ent.google_places::text as venue_google_places_text
        FROM posters p
        JOIN events e ON p.poster_id = e.poster_id
        LEFT JOIN entities ent ON p.poster_id = ent.poster_id 
            AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
            AND ent.google_places IS NOT NULL
        WHERE p.status = 'enriched'
        AND e.title IS NOT NULL
        ORDER BY 
            CASE WHEN e.event_datetime IS NOT NULL 
                 THEN e.event_datetime 
                 ELSE p.enriched_at 
            END DESC
    """
    
    rows = await conn.fetch(query)
    
    for row in rows:
        row_poster_id = str(row['poster_id'])
        row_title = row['title']
        
        # If we extracted a poster_id from the slug, try direct match first
        if poster_id_from_slug and row_poster_id.startswith(poster_id_from_slug):
            # Verify city matches if city_slug provided
            if city_slug:
                venue_city = None
                venue_google_places_raw = row.get('venue_google_places_text')
                if venue_google_places_raw:
                    venue_city = extract_city_from_google_places(venue_google_places_raw)
                
                if venue_city:
                    venue_city_slug = create_slug(venue_city)
                    if venue_city_slug == city_slug:
                        logger.info(f"  Found by poster_id prefix: {row_title} (city: {venue_city}, poster_id: {row_poster_id})")
                        return row_poster_id
                else:
                    # No city in database, but we have city_slug - skip
                    continue
            else:
                # No city_slug provided, match by poster_id prefix only
                logger.info(f"  Found by poster_id prefix: {row_title} (poster_id: {row_poster_id})")
                return row_poster_id
        
        # Fallback: Match by title slug and city
        if row_title:
            title_slug = create_slug(row_title)
            
            # Check if base_event_slug matches title_slug (with or without poster_id suffix)
            if title_slug == base_event_slug or event_slug.startswith(title_slug + '-'):
                # Verify city matches if city_slug provided
                if city_slug:
                    venue_city = None
                    venue_google_places_raw = row.get('venue_google_places_text')
                    if venue_google_places_raw:
                        venue_city = extract_city_from_google_places(venue_google_places_raw)
                    
                    if venue_city:
                        venue_city_slug = create_slug(venue_city)
                        if venue_city_slug == city_slug:
                            logger.info(f"  Found by title slug: {row_title} (city: {venue_city}, poster_id: {row_poster_id})")
                            return row_poster_id
                else:
                    # No city_slug provided, match by title slug only
                    logger.info(f"  Found by title slug: {row_title} (poster_id: {row_poster_id})")
                    return row_poster_id
    
    return None


async def delete_poster_by_id(poster_id: str, conn) -> bool:
    """
    Delete poster and all related data.
    
    @type poster_id: str
    @param poster_id: Poster UUID
    
    @type conn: asyncpg.Connection
    @param conn: Database connection
    
    @rtype: bool
    @return: True if deleted successfully, False otherwise
    """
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
        logger.info("Deleting entities...")
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        
        logger.info("Deleting events...")
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        
        logger.info("Deleting vision_analysis...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        
        logger.info("Deleting poster...")
        await conn.execute("DELETE FROM posters WHERE poster_id = $1", poster_id)
        
        logger.info(f"✅ Successfully deleted poster {poster_id} and all enrichment data")
        return True
            
    except Exception as e:
        logger.error(f"❌ Failed to delete poster {poster_id}: {e}", exc_info=True)
        return False


async def main():
    """Main execution function."""
    if len(sys.argv) < 2:
        print("Usage: python scripts/db/delete_event_by_slug.py <slug_or_url> [--yes]")
        print("")
        print("Examples:")
        print('  python scripts/db/delete_event_by_slug.py "utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2"')
        print('  python scripts/db/delete_event_by_slug.py "http://localhost:8000/#utrecht-de-grote-nijverheid-kunstveiling-0b9c40ac-2" --yes')
        sys.exit(1)
    
    url_or_slug = sys.argv[1]
    skip_confirm = '--yes' in sys.argv or '-y' in sys.argv
    
    # Parse slug from URL
    city_slug, event_slug = parse_slug_from_url(url_or_slug)
    
    logger.info("=" * 60)
    logger.info("Delete Event by Slug")
    logger.info("=" * 60)
    logger.info("")
    logger.info(f"Input: {url_or_slug}")
    if city_slug:
        logger.info(f"City slug: {city_slug}")
    logger.info(f"Event slug: {event_slug}")
    logger.info("")
    
    # Get database URL (prefer SUPABASE_DATABASE_URL for test DB)
    database_url = os.getenv('SUPABASE_DATABASE_URL') or os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    if not database_url:
        logger.error("SUPABASE_DATABASE_URL, DATABASE_URL_LOCAL, or DATABASE_URL environment variable not found")
        logger.error("")
        logger.error("For test database (Supabase):")
        logger.error("  Set SUPABASE_DATABASE_URL in .env file")
        logger.error("")
        sys.exit(1)
    
    # Warn if using production database
    if 'supabase.co' in database_url or 'pooler.supabase.com' in database_url:
        logger.warning("⚠️  Using SUPABASE database connection")
        logger.warning("   Make sure this is the TEST database, not production!")
        logger.warning("")
        if not skip_confirm:
            response = input("Continue? (y/n): ")
            if response.lower() != 'y':
                logger.info("Cancelled")
                sys.exit(0)
    
    try:
        logger.info("Connecting to database...")
        conn = await asyncpg.connect(database_url)
        
        try:
            # Find poster by slug
            logger.info("Searching for poster...")
            poster_id = await find_poster_by_slug(city_slug, event_slug, conn)
            
            if not poster_id:
                logger.error(f"❌ Poster not found for slug: {event_slug}")
                if city_slug:
                    logger.error(f"   City: {city_slug}")
                logger.error("")
                logger.error("Make sure:")
                logger.error("  1. The event exists in the database")
                logger.error("  2. The slug matches exactly")
                logger.error("  3. You're connected to the correct database (test vs production)")
                sys.exit(1)
            
            logger.info("")
            logger.info(f"Found poster_id: {poster_id}")
            logger.info("")
            
            # Confirm deletion
            if not skip_confirm:
                response = input("Delete this poster and all related data? (yes/no): ")
                if response.lower() != 'yes':
                    logger.info("Cancelled")
                    sys.exit(0)
            
            logger.info("")
            
            # Delete poster
            success = await delete_poster_by_id(poster_id, conn)
            
            if success:
                logger.info("")
                logger.info("=" * 60)
                logger.info("✅ Deletion completed successfully!")
                logger.info("=" * 60)
                return 0
            else:
                logger.error("")
                logger.error("=" * 60)
                logger.error("❌ Deletion failed")
                logger.error("=" * 60)
                return 1
                
        finally:
            await conn.close()
            logger.info("Database connection closed")
            
    except Exception as e:
        logger.error(f"❌ Error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
