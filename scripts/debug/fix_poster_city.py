#!/usr/bin/env python3
"""
Fix city extraction for a specific poster by updating the stored Google Places data.

This script:
1. Retrieves the venue entity for a poster
2. Ensures addressComponents (camelCase) is present in addition to address_components
3. If addressComponents is missing, extracts city from formatted address and adds it
4. Updates the stored data
"""

import asyncio
import json
import os
import sys
from pathlib import Path

import asyncpg
from dotenv import load_dotenv

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

from apps.frontend.database import extract_city_from_google_places

load_dotenv()


async def fix_poster_city(poster_id: str):
    """Fix city extraction for a specific poster."""
    conn = await asyncpg.connect(os.getenv("DATABASE_URL"))

    try:
        # Get venue entity
        venue = await conn.fetchrow(
            """
            SELECT entity_id, name, google_places
            FROM entities
            WHERE poster_id = $1 AND entity_type = $2
        """,
            poster_id,
            "venue",
        )

        if not venue:
            print(f"❌ No venue found for poster {poster_id}")
            return

        print(f"✅ Found venue: {venue['name']}")

        if not venue["google_places"]:
            print("❌ No google_places data stored")
            return

        gp = venue["google_places"]
        updated = False

        # Check if addressComponents (camelCase) exists
        if "addressComponents" not in gp or not gp["addressComponents"]:
            print("⚠️  addressComponents (camelCase) missing, adding it...")

            # Use address_components if available, otherwise create from formatted address
            if "address_components" in gp and gp["address_components"]:
                gp["addressComponents"] = gp["address_components"]
                updated = True
                print("   ✅ Copied from address_components")
            else:
                # Try to extract city from formatted address and create addressComponents
                address = (
                    gp.get("address", "")
                    or gp.get("formattedAddress", "")
                    or gp.get("formatted_address", "")
                )
                if address:
                    print(f"   📍 Formatted address: {address}")
                    # Try to extract city using the extraction function
                    extracted_city = extract_city_from_google_places(gp)
                    if extracted_city:
                        print(f"   ✅ Extracted city: {extracted_city}")
                        # Create a minimal addressComponents entry
                        gp["addressComponents"] = [
                            {
                                "longText": extracted_city,
                                "shortText": extracted_city,
                                "types": ["locality"],
                            }
                        ]
                        gp["address_components"] = gp["addressComponents"]
                        updated = True
                    else:
                        print("   ⚠️  Could not extract city from address")

        # Ensure address_components exists if addressComponents does
        if "addressComponents" in gp and gp["addressComponents"] and "address_components" not in gp:
            gp["address_components"] = gp["addressComponents"]
            updated = True
            print("   ✅ Added address_components from addressComponents")

        # Test extraction
        extracted_city = extract_city_from_google_places(gp)
        if extracted_city:
            print(f"\n✅ City extraction test: '{extracted_city}'")
        else:
            print("\n❌ City extraction test failed!")
            print(f"   Address: {gp.get('address', '') or gp.get('formattedAddress', '')}")
            print(f"   addressComponents: {gp.get('addressComponents', [])}")
            print(f"   address_components: {gp.get('address_components', [])}")

        # Update database if changes were made
        if updated:
            await conn.execute(
                """
                UPDATE entities
                SET google_places = $1::jsonb, updated_at = NOW()
                WHERE entity_id = $2
            """,
                json.dumps(gp),
                venue["entity_id"],
            )
            print(f"\n✅ Updated venue entity {venue['entity_id']} in database")
        else:
            print("\n✅ No updates needed - data already correct")

    finally:
        await conn.close()


if __name__ == "__main__":
    poster_id = sys.argv[1] if len(sys.argv) > 1 else "df9d6682-6e29-46f1-a839-59549a4c03cf"
    asyncio.run(fix_poster_city(poster_id))
