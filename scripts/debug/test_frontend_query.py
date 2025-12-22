#!/usr/bin/env python3
"""Test frontend database query."""

import asyncio
import json
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()


async def test_query(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        # Simulate frontend query
        event_row = await conn.fetchrow(
            """
            SELECT
                p.poster_id, p.file_path, p.status,
                p.poster_text, p.overall_theme, p.visual_style,
                p.target_audience, p.atmosphere,
                p.atmosphere_tags, p.audience_tags,
                p.website_url, p.website_source,
                p.enriched_at,
                e.event_id, e.title, e.description,
                e.schedule, e.event_datetime, e.event_datetimes,
                e.location, e.performers,
                e.pricing,
                v.vision_context
            FROM posters p
            LEFT JOIN events e ON p.poster_id = e.poster_id
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.poster_id = $1 AND p.status = 'enriched'
        """,
            poster_id,
        )

        if not event_row:
            print("No event_row found")
            return

        print("Event Row Fields:")
        print(f'  event_id: {event_row.get("event_id")}')
        print(f'  title: {event_row.get("title")}')
        print(f'  description: {event_row.get("description")}')
        print(f'  schedule: {event_row.get("schedule")}')
        print(f'  event_datetime: {event_row.get("event_datetime")}')
        print(f'  location: {event_row.get("location")}')
        print(f'  performers: {event_row.get("performers")}')
        print(f'  pricing type: {type(event_row.get("pricing"))}')
        print(f'  pricing: {event_row.get("pricing")}')

        # Check venue
        venue_rows = await conn.fetch(
            "SELECT name, google_places FROM entities WHERE poster_id = $1 AND entity_type = 'venue'",
            poster_id,
        )
        print(f"\nVenue entities: {len(venue_rows)}")
        for v in venue_rows:
            print(f'  Name: {v["name"]}')
            places = v["google_places"]
            if isinstance(places, str):
                places = json.loads(places)
            print(
                f'  Google Places address: {places.get("address") if isinstance(places, dict) else "N/A"}'
            )

    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "5e03b550-c31a-4f5b-9672-8c73f4f6fe35"
    asyncio.run(test_query(poster_id))
