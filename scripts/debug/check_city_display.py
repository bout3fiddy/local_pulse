#!/usr/bin/env python3
"""Check if city is properly extracted and available for frontend display."""
import asyncio
import os
import sys
import json
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
import asyncpg
from apps.frontend.database import extract_city_from_google_places, Database

load_dotenv()

async def check_city_display(poster_id):
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    conn = await asyncpg.connect(db_url)
    try:
        # Simulate what frontend does - get event summary
        db = Database()
        await db.connect()
        
        try:
            # Get filter options (cities)
            filter_options = await db.get_filter_options()
            print('=' * 60)
            print('CITY FILTER OPTIONS')
            print('=' * 60)
            print(f'Available cities: {filter_options.cities}')
            print(f'Total cities: {len(filter_options.cities)}')
            
            # Check if Utrecht is in the list
            if 'Utrecht' in filter_options.cities or 'utrecht' in [c.lower() for c in filter_options.cities]:
                print('✅ Utrecht found in city filter options!')
            else:
                print('❌ Utrecht NOT found in city filter options')
            
            # Get event summary for this poster
            events = await db.get_all_events(limit=100)
            print('\n' + '=' * 60)
            print('EVENT SUMMARIES')
            print('=' * 60)
            
            found_poster = False
            for event in events:
                if event.poster.poster_id == poster_id:
                    found_poster = True
                    print(f'Title: {event.title}')
                    print(f'Venue City: {event.venue_city}')
                    print(f'Venue Name: {event.venue_name}')
                    print(f'Location: {event.location}')
                    if event.venue_city:
                        print('✅ City is populated in EventSummary!')
                    else:
                        print('❌ City is NOT populated in EventSummary')
                    break
            
            if not found_poster:
                print(f'⚠️  Poster {poster_id} not found in event summaries')
                
        finally:
            await db.disconnect()
        
    finally:
        await conn.close()

if __name__ == '__main__':
    poster_id = sys.argv[1] if len(sys.argv) > 1 else '2aa51a07-837b-48d3-b778-67904d958ed7'
    asyncio.run(check_city_display(poster_id))
