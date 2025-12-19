#!/usr/bin/env python3
"""List all events to find duplicates."""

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

async def list_all_events():
    """List all events."""
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    conn = await asyncpg.connect(db_url)
    
    try:
        query = """
            SELECT 
                e.poster_id,
                e.title,
                e.location,
                p.status,
                ent.name as venue_name,
                ent.google_places::text as venue_places
            FROM events e
            JOIN posters p ON e.poster_id = p.poster_id
            LEFT JOIN entities ent ON e.poster_id = ent.poster_id 
                AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                AND ent.google_places IS NOT NULL
            ORDER BY e.title, e.poster_id
        """
        
        rows = await conn.fetch(query)
        
        print(f"\nAll Events ({len(rows)} total):")
        print("=" * 100)
        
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
            
            city_display = venue_city or "Unknown"
            poster_id_str = str(row['poster_id'])
            print(f"{poster_id_str[:8]}... | {row['title'][:50]:<50} | {city_display:<15} | {row['status']}")
        
    finally:
        await conn.close()

if __name__ == '__main__':
    asyncio.run(list_all_events())










