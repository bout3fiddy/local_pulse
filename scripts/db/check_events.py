#!/usr/bin/env python3
"""Check events for a poster."""
import asyncio
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv
import asyncpg
import json

load_dotenv()

async def check_events(poster_id):
    db_url = os.getenv('DATABASE_URL_LOCAL') or os.getenv('DATABASE_URL')
    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            'SELECT event_id, title, event_datetime, pricing, location, schedule FROM events WHERE poster_id = $1',
            poster_id
        )
        print(f'Found {len(rows)} events:')
        for row in rows:
            print(f'  Event ID: {row["event_id"]}')
            print(f'  Title: {row["title"]}')
            print(f'  DateTime: {row["event_datetime"]}')
            print(f'  Schedule: {row["schedule"]}')
            print(f'  Pricing: {row["pricing"]}')
            print(f'  Location: {row["location"]}')
            print()
    finally:
        await conn.close()

if __name__ == '__main__':
    poster_id = sys.argv[1] if len(sys.argv) > 1 else 'b1d26350-078a-4e1f-be32-96c948018328'
    asyncio.run(check_events(poster_id))
