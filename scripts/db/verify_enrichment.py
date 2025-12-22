#!/usr/bin/env python3
"""Verify enrichment results for a poster."""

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


async def verify_enrichment(poster_id):
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)
    try:
        # Get event details
        event_row = await conn.fetchrow(
            """
            SELECT
                e.event_id, e.title, e.description,
                e.schedule, e.event_datetime,
                e.location, e.performers,
                e.pricing,
                p.user_provided_url, p.website_url
            FROM events e
            JOIN posters p ON e.poster_id = p.poster_id
            WHERE e.poster_id = $1
        """,
            poster_id,
        )

        if not event_row:
            print("❌ No event found")
            return

        print("=" * 60)
        print("EVENT DETAILS")
        print("=" * 60)
        print(f'Title: {event_row.get("title")}')
        print(f'Description: {event_row.get("description")}')
        print(f'Event DateTime: {event_row.get("event_datetime")}')
        print(f'Schedule: {event_row.get("schedule")}')
        print(f'Location: {event_row.get("location")}')
        print(f'Performers: {event_row.get("performers")}')
        print(
            f'Pricing: {json.dumps(event_row.get("pricing"), indent=2) if event_row.get("pricing") else None}'
        )
        print(f'User Provided URL: {event_row.get("user_provided_url")}')
        print(f'Website URL: {event_row.get("website_url")}')

        # Get context document
        context_row = await conn.fetchrow(
            """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """,
            poster_id,
        )

        if context_row:
            context_doc = context_row.get("context_document", "")
            print("\n" + "=" * 60)
            print("CONTEXT DOCUMENT (first 2000 chars)")
            print("=" * 60)
            print(context_doc[:2000])
            if len(context_doc) > 2000:
                print(f"\n... (truncated, total length: {len(context_doc)} chars)")

        # Count entities
        entity_count = await conn.fetchval(
            "SELECT COUNT(*) FROM entities WHERE poster_id = $1", poster_id
        )
        print("\n" + "=" * 60)
        print(f"ENTITIES COUNT: {entity_count}")
        print("=" * 60)

    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "2aa51a07-837b-48d3-b778-67904d958ed7"
    asyncio.run(verify_enrichment(poster_id))
