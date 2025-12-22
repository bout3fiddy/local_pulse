#!/usr/bin/env python3
"""
Update poster location information and trigger re-enrichment.

Usage:
    python scripts/update_location_and_reenrich.py <poster_id> "<location_info>"

Example:
    python scripts/update_location_and_reenrich.py cebbb6a3-e790-43b3-9547-b4744dd90d5d "SETUP, Nijverheidskade 13, 3534 AZ Utrecht, 030 204 0201, https://www.setup.nl/"
"""

import asyncio
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from dotenv import load_dotenv

load_dotenv()

import asyncpg
from google.cloud import secretmanager

from apps.enrichment.config import load_config
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor

PROJECT_ID = "localpulse-469114"


def get_production_database_url() -> str:
    """
    Get production database URL from Google Cloud Secret Manager.

    @return: Database connection string
    @rtype: str
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        # Try SUPABASE_DATABASE_URL first (production uses Supabase)
        name = f"projects/{PROJECT_ID}/secrets/SUPABASE_DATABASE_URL/versions/latest"
        response = client.access_secret_version(request={"name": name})
        return response.payload.data.decode("UTF-8")
    except Exception as e:
        print(f"Failed to fetch SUPABASE_DATABASE_URL, trying DATABASE_URL: {e}")
        try:
            # Fallback to DATABASE_URL
            name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("UTF-8")
        except Exception as e2:
            raise ValueError(f"Failed to fetch database URL from Secret Manager: {e2}") from e2


async def update_location_and_reenrich(poster_id: str, location_info: str):
    """
    Update poster location information and trigger re-enrichment.

    @param poster_id: UUID of the poster
    @type poster_id: str
    @param location_info: Full location information string
    @type location_info: str
    """
    # Get production database URL
    database_url = get_production_database_url()
    print("✅ Connected to production database")

    # Create connection pool
    db_pool = await asyncpg.create_pool(
        database_url,
        statement_cache_size=0,  # Disable for pgbouncer compatibility
        min_size=1,
        max_size=5,
    )

    try:
        # Step 1: Update location_hint in database
        print("\n" + "=" * 80)
        print("STEP 1: UPDATING LOCATION INFORMATION")
        print("=" * 80)

        async with db_pool.acquire() as conn:
            # Get current poster info
            row = await conn.fetchrow(
                """
                SELECT poster_id, location_hint, extra_context, user_provided_urls
                FROM posters
                WHERE poster_id = $1
            """,
                poster_id,
            )

            if not row:
                print(f"❌ Poster {poster_id} not found")
                return

            print(f"📋 Current location_hint: {row['location_hint']}")
            print(f"📋 Current extra_context: {row['extra_context']}")

            # Update location_hint
            await conn.execute(
                """
                UPDATE posters
                SET location_hint = $1,
                    updated_at = NOW()
                WHERE poster_id = $2
            """,
                location_info,
                poster_id,
            )

            print(f"✅ Updated location_hint to: {location_info}")

            # Verify update
            updated_row = await conn.fetchrow(
                """
                SELECT location_hint FROM posters WHERE poster_id = $1
            """,
                poster_id,
            )
            print(f"✅ Verified: {updated_row['location_hint']}")

        # Step 2: Clear existing enrichment data to force re-enrichment
        print("\n" + "=" * 80)
        print("STEP 2: CLEARING EXISTING ENRICHMENT DATA")
        print("=" * 80)

        async with db_pool.acquire() as conn:
            # Clear vision_analysis, entities, and events
            await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
            await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
            await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

            # Reset poster status
            await conn.execute(
                """
                UPDATE posters
                SET status = 'pending_pre_enrichment',
                    enriched_at = NULL,
                    vision_status = 'pending_vision',
                    vision_completed_at = NULL
                WHERE poster_id = $1
            """,
                poster_id,
            )

            print("✅ Cleared vision_analysis, entities, and events")
            print("✅ Reset poster status to 'pending_pre_enrichment'")

        # Step 3: Run Stage 2 Pre-enrichment
        print("\n" + "=" * 80)
        print("STEP 3: STAGE 2 PRE-ENRICHMENT")
        print("=" * 80)

        enrichment_config = load_config()
        pre_enricher = PreEnrichmentProcessor(db_pool, enrichment_config)

        pre_result = await pre_enricher.process(poster_id, force=True)

        if not pre_result.success:
            print(f"❌ Stage 2 failed: {pre_result.error}")
            return

        print(f"✅ Stage 2 complete: {pre_result.processing_time:.2f}s")
        print(f"   Context Doc: {len(pre_result.context_doc)} characters")

        # Step 4: Run Stage 3 Deep Enrichment
        print("\n" + "=" * 80)
        print("STEP 4: STAGE 3 DEEP ENRICHMENT")
        print("=" * 80)

        deep_enricher = DeepEnrichmentProcessor(db_pool, enrichment_config)
        deep_result = await deep_enricher.process(poster_id, force=True)

        if not deep_result.success:
            print(f"❌ Stage 3 failed: {deep_result.error}")
            return

        print(f"✅ Stage 3 complete: {deep_result.processing_time:.2f}s")
        print(f"   Entities enriched: {deep_result.entities_enriched}")

        # Step 5: Verify location was updated in events table
        print("\n" + "=" * 80)
        print("STEP 5: VERIFYING RESULTS")
        print("=" * 80)

        async with db_pool.acquire() as conn:
            event_row = await conn.fetchrow(
                """
                SELECT event_id, title, location, event_datetime
                FROM events
                WHERE poster_id = $1
                LIMIT 1
            """,
                poster_id,
            )

            if event_row:
                print(f"✅ Event Title: {event_row['title']}")
                print(f"✅ Event Location: {event_row['location']}")
                print(f"✅ Event DateTime: {event_row['event_datetime']}")
            else:
                print("⚠️  No event found after enrichment")

            # Check venue entity
            venue_row = await conn.fetchrow(
                """
                SELECT name, entity_type, google_places::text as google_places_text
                FROM entities
                WHERE poster_id = $1
                AND entity_type IN ('Venue', 'venue', 'VENUE')
                LIMIT 1
            """,
                poster_id,
            )

            if venue_row:
                print(f"\n✅ Venue Entity: {venue_row['name']}")
                print(f"   Type: {venue_row['entity_type']}")
                if venue_row["google_places_text"]:
                    print(f"   Google Places: {venue_row['google_places_text'][:200]}...")
            else:
                print("\n⚠️  No venue entity found")

        print("\n" + "=" * 80)
        print("✅ RE-ENRICHMENT COMPLETE")
        print("=" * 80)

    finally:
        await db_pool.close()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print('Usage: python scripts/update_location_and_reenrich.py <poster_id> "<location_info>"')
        print("\nExample:")
        print(
            '  python scripts/update_location_and_reenrich.py cebbb6a3-e790-43b3-9547-b4744dd90d5d "SETUP, Nijverheidskade 13, 3534 AZ Utrecht, 030 204 0201, https://www.setup.nl/"'
        )
        sys.exit(1)

    poster_id = sys.argv[1]
    location_info = sys.argv[2]

    asyncio.run(update_location_and_reenrich(poster_id, location_info))
