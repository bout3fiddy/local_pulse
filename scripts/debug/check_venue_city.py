#!/usr/bin/env python3
"""Check venue city extraction for a poster."""

import asyncio
import json
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

from apps.frontend.database import extract_city_from_google_places

load_dotenv()


async def check_venue_city(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        # Check venue entity
        venue_row = await conn.fetchrow(
            """
            SELECT
                entity_id, name, entity_type, confidence,
                google_places::text as google_places_raw
            FROM entities
            WHERE poster_id = $1
            AND entity_type IN ('Venue', 'venue', 'VENUE')
            ORDER BY confidence DESC NULLS LAST
            LIMIT 1
        """,
            poster_id,
        )

        if not venue_row:
            print("❌ No venue entity found")
            return

        print("=" * 60)
        print("VENUE ENTITY")
        print("=" * 60)
        print(f'Name: {venue_row.get("name")}')
        print(f'Type: {venue_row.get("entity_type")}')
        print(f'Confidence: {venue_row.get("confidence")}')

        google_places_raw = venue_row.get("google_places_raw")
        if google_places_raw:
            google_places = json.loads(google_places_raw)
            print("\nGoogle Places Data:")
            print(json.dumps(google_places, indent=2)[:1000])
            if len(json.dumps(google_places, indent=2)) > 1000:
                print("... (truncated)")

            # Try to extract city
            city = extract_city_from_google_places(google_places)
            print(f"\n✅ Extracted City: {city}")
            if not city:
                print("⚠️  City extraction failed!")
                print("\nTrying to debug extraction...")
                # Check addressComponents
                if "addressComponents" in google_places:
                    print(f'addressComponents: {google_places["addressComponents"]}')
                if "address_components" in google_places:
                    print(f'address_components: {google_places["address_components"]}')
                if "formattedAddress" in google_places:
                    print(f'formattedAddress: {google_places["formattedAddress"]}')
                if "formatted_address" in google_places:
                    print(f'formatted_address: {google_places["formatted_address"]}')
        else:
            print("❌ No Google Places data found")

        # Check event location
        event_row = await conn.fetchrow(
            """
            SELECT location
            FROM events
            WHERE poster_id = $1
            LIMIT 1
        """,
            poster_id,
        )

        if event_row:
            print("\n" + "=" * 60)
            print("EVENT LOCATION")
            print("=" * 60)
            print(f'Location: {event_row.get("location")}')

    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "2aa51a07-837b-48d3-b778-67904d958ed7"
    asyncio.run(check_venue_city(poster_id))
