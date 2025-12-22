#!/usr/bin/env python3
"""Check poster data after enrichment."""

import asyncio
import json
import os
import sys
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))
load_dotenv()


async def check_poster(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        # Check event and venue
        row = await conn.fetchrow(
            """
            SELECT e.title, e.event_datetime, e.location,
                   ent.name as venue_name, ent.google_places::text as venue_places
            FROM events e
            JOIN entities ent ON e.poster_id = ent.poster_id AND ent.entity_type = 'venue'
            WHERE e.poster_id = $1
        """,
            poster_id,
        )
        if row:
            print("=" * 60)
            print("EVENT DATA")
            print("=" * 60)
            print(f'Event: {row["title"]}')
            print(f'Date: {row["event_datetime"]}')
            print(f'Location: {row["location"]}')
            print(f'Venue: {row["venue_name"]}')
            places = json.loads(row["venue_places"]) if row["venue_places"] else {}
            if places.get("address"):
                print(f'Venue Address: {places["address"]}')
            if places.get("addressComponents"):
                for comp in places["addressComponents"]:
                    if "locality" in comp.get("types", []):
                        city = comp.get("longText") or comp.get("longName")
                        print(f"Venue City: {city}")

        # Check vision analysis
        va_row = await conn.fetchrow(
            """
            SELECT va.poster_text, va.extracted_events::text
            FROM vision_analysis va
            WHERE va.poster_id = $1
        """,
            poster_id,
        )
        if va_row:
            print()
            print("=" * 60)
            print("VISION ANALYSIS")
            print("=" * 60)
            print("Poster text (first 300 chars):")
            print(va_row["poster_text"][:300] if va_row["poster_text"] else "None")
            print()
            events = json.loads(va_row["extracted_events"]) if va_row["extracted_events"] else []
            if events:
                print("Extracted events:")
                for e in events:
                    print(f'  Title: {e.get("title")}')
                    print(f'  Datetime: {e.get("datetime")}')
                    print(f'  Schedule: {e.get("schedule")}')
        else:
            print("No vision analysis found")
    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "df9d6682-6e29-46f1-a839-59549a4c03cf"
    asyncio.run(check_poster(poster_id))
