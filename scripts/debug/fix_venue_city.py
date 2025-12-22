#!/usr/bin/env python3
"""
Fix venue city data for a specific poster.

This script helps fix venue matching issues by re-searching Google Places
with better city context. For the De Sering case, it searches with "Amsterdam"
to find the correct venue.

Usage:
    python scripts/db/fix_venue_city.py <poster_id> [city_context]

Example:
    python scripts/db/fix_venue_city.py 86fc06c2-b9cc-4052-94d3-cc0204cc7482 Amsterdam
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Optional

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

from apps.enrichment.extractors.google_places_extractor import GooglePlacesExtractor

load_dotenv()


async def fix_venue_city(poster_id: str, city_context: Optional[str] = None):
    """
    Fix venue city by re-searching Google Places with better context.

    @param poster_id: Poster UUID to fix
    @type poster_id: str
    @param city_context: City name to use in search (e.g., "Amsterdam")
    @type city_context: Optional[str]
    """
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)

    try:
        # Get venue entity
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

        venue_name = venue_row.get("name")
        print(f"📍 Current venue: {venue_name}")

        # Get current city
        google_places_raw = venue_row.get("google_places_raw")
        current_city = None
        if google_places_raw:
            google_places = json.loads(google_places_raw)
            address = google_places.get("address", "") or google_places.get("formattedAddress", "")
            if address:
                # Extract city from address
                parts = [p.strip() for p in address.split(",")]
                for part in reversed(parts):
                    if (
                        part
                        and len(part) > 2
                        and len(part) < 50
                        and part.lower() not in ["netherlands", "nederland", "nl"]
                    ):
                        current_city = part
                        break

        print(f'📍 Current city: {current_city or "Unknown"}')

        if not city_context:
            print("\n⚠️  No city context provided. Use: python fix_venue_city.py <poster_id> <city>")
            print(
                "   Example: python fix_venue_city.py 86fc06c2-b9cc-4052-94d3-cc0204cc7482 Amsterdam"
            )
            return

        # Search Google Places with city context
        print(f'\n🔍 Searching Google Places for "{venue_name} {city_context}"...')
        extractor = GooglePlacesExtractor()
        results = extractor.search_places(f"{venue_name} {city_context}", max_results=5)

        if not results:
            print("❌ No results found")
            return

        print(f"\n✅ Found {len(results)} results:")
        for i, place in enumerate(results, 1):
            place_name = place.get("name", "Unknown")
            place_address = place.get("address", "N/A")
            place_rating = place.get("rating", 0)
            print(f"\n{i}. {place_name}")
            print(f"   Address: {place_address}")
            print(f"   Rating: {place_rating}")

        # Use first result (best match)
        best_match = results[0]
        print(f'\n✅ Using best match: {best_match.get("name")}')
        print(f'   Address: {best_match.get("address")}')

        # Update venue entity with new Google Places data
        new_google_places = {
            "name": best_match.get("name"),
            "address": best_match.get("address"),
            "formattedAddress": best_match.get("address"),
            "rating": best_match.get("rating"),
            "website": best_match.get("website"),
            "phone": best_match.get("phone_international") or best_match.get("phone_national"),
            "google_maps_uri": best_match.get("google_maps_uri"),
            "addressComponents": best_match.get("address_components", []),
        }

        entity_id = venue_row.get("entity_id")
        await conn.execute(
            """
            UPDATE entities
            SET google_places = $1::jsonb
            WHERE entity_id = $2
        """,
            json.dumps(new_google_places),
            entity_id,
        )

        print(f"\n✅ Updated venue entity {entity_id} with new Google Places data")
        print("   The city should now be correctly extracted on next page load.")

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback

        traceback.print_exc()
    finally:
        await conn.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    poster_id = sys.argv[1]
    city_context = sys.argv[2] if len(sys.argv) > 2 else None

    asyncio.run(fix_venue_city(poster_id, city_context))
