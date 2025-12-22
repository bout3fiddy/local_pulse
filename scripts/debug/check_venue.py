#!/usr/bin/env python3
"""Check venue for a poster."""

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


async def check_venue(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            "SELECT name, entity_type, google_places FROM entities WHERE poster_id = $1 AND entity_type = 'venue'",
            poster_id,
        )
        print(f"Found {len(rows)} venue entities:")
        for row in rows:
            print(f'  Name: {row["name"]}')
            print(f'  Type: {row["entity_type"]}')
            places = row["google_places"]
            if isinstance(places, str):
                places = json.loads(places)
            if places:
                print(f'  Address: {places.get("address") or places.get("formattedAddress")}')
                print(f'  Rating: {places.get("rating")}')
            print()
    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "5e03b550-c31a-4f5b-9672-8c73f4f6fe35"
    asyncio.run(check_venue(poster_id))
