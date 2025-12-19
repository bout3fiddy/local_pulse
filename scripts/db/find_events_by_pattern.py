#!/usr/bin/env python3
"""Find events by title pattern to help identify duplicates."""

import asyncio
import json
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
import asyncpg

load_dotenv()

async def find_events(pattern: str):
    """Find events matching pattern."""
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    conn = await asyncpg.connect(db_url)
    
    try:
        query = """
            SELECT 
                e.poster_id,
                e.title,
                e.location,
                ent.name as venue_name,
                ent.google_places::text as venue_places
            FROM events e
            JOIN posters p ON e.poster_id = p.poster_id
            LEFT JOIN entities ent ON e.poster_id = ent.poster_id 
                AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                AND ent.google_places IS NOT NULL
            WHERE LOWER(e.title) LIKE LOWER($1)
            ORDER BY e.title
        """
        
        rows = await conn.fetch(query, f"%{pattern}%")
        
        print(f"\nFound {len(rows)} event(s) matching '{pattern}':")
        print("=" * 80)
        
        for row in rows:
            venue_city = None
            if row['venue_places']:
                places = json.loads(row['venue_places'])
                # Extract city
                for comp in places.get('addressComponents', []):
                    if 'locality' in comp.get('types', []):
                        venue_city = comp.get('longText') or comp.get('longName')
                        break
                if not venue_city:
                    for comp in places.get('address_components', []):
                        if 'locality' in comp.get('types', []):
                            venue_city = comp.get('long_name')
                            break
            
            print(f"\nPoster ID: {row['poster_id']}")
            print(f"Title: {row['title']}")
            print(f"Location: {row['location']}")
            print(f"Venue: {row['venue_name']}")
            print(f"City: {venue_city}")
            print("-" * 80)
        
    finally:
        await conn.close()

if __name__ == '__main__':
    patterns = ["Crafty Christmas", "Dutch Practice", "Taalcafe", "Kerstmarkt"]
    
    for pattern in patterns:
        asyncio.run(find_events(pattern))










