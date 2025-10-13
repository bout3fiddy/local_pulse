#!/usr/bin/env python3
"""
Reset and Re-Enrich Poster with Specialized Enrichers

Finds the DB's Collectief poster (with ORTEGA/FARER),
resets it to pending_enrichment, and triggers re-enrichment.
"""

import asyncio
import asyncpg
import requests
import json

async def main():
    # Connect to GCP Cloud SQL
    print("Connecting to GCP Cloud SQL...")
    conn = await asyncpg.connect(
        host='104.155.57.169',
        user='postgres',
        password='LocalPulse_2025_Secure',
        database='de-onderbuik-db'
    )
    
    print("✓ Connected\n")
    
    # Find the DB's Collectief poster
    print("Finding poster with ORTEGA/FARER...")
    posters = await conn.fetch("""
        SELECT poster_id, poster_text, status, enriched_at, file_path
        FROM posters
        WHERE poster_text LIKE '%ORTEGA%' AND poster_text LIKE '%FARER%'
        ORDER BY processing_date DESC
        LIMIT 1
    """)
    
    if not posters:
        print("❌ No poster found with ORTEGA and FARER")
        await conn.close()
        return
    
    poster = posters[0]
    poster_id = poster['poster_id']
    
    print(f"✓ Found poster:")
    print(f"  ID: {poster_id}")
    print(f"  Status: {poster['status']}")
    print(f"  File: {poster['file_path']}")
    
    # Check current entity count
    entity_count = await conn.fetchval(
        "SELECT COUNT(*) FROM entities WHERE poster_id = $1",
        poster_id
    )
    
    event_count = await conn.fetchval(
        "SELECT COUNT(*) FROM events WHERE poster_id = $1",
        poster_id
    )
    
    print(f"\n  Current enrichment:")
    print(f"    Entities: {entity_count}")
    print(f"    Events: {event_count}")
    
    print(f"\n⚠️  Resetting poster for re-enrichment...")
    
    # Delete entities and events
    async with conn.transaction():
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        await conn.execute("""
            UPDATE posters
            SET status = 'pending_enrichment',
                enriched_at = NULL
            WHERE poster_id = $1
        """, poster_id)
    
    print(f"✓ Reset complete - status is now 'pending_enrichment'\n")
    
    await conn.close()
    
    # Trigger enrichment
    print('=' * 80)
    print("Triggering enrichment worker...")
    print('=' * 80)
    
    url = "https://enrichment-worker-940133235587.europe-west1.run.app/process"
    
    print(f"\nPOST {url}\n")
    response = requests.post(url, timeout=120)
    
    result = response.json()
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(result, indent=2)}")
    
    if result.get('status') == 'success' and result.get('processed', 0) > 0:
        print(f"\n✅ Enrichment started!")
        print(f"\n⏳ Waiting 45 seconds for enrichment to complete...")
        await asyncio.sleep(45)
        
        # Check results
        conn = await asyncpg.connect(
            host='104.155.57.169',
            user='postgres',
            password='LocalPulse_2025_Secure',
            database='de-onderbuik-db'
        )
        
        updated = await conn.fetchrow("""
            SELECT status, enriched_at FROM posters WHERE poster_id = $1
        """, poster_id)
        
        print(f"\n📊 Status after enrichment: {updated['status']}")
        
        if updated['status'] == 'enriched':
            print(f"   Enriched at: {updated['enriched_at']}")
            
            # Check ORTEGA and FARER
            ortega = await conn.fetchrow("""
                SELECT name, description, spotify
                FROM entities
                WHERE poster_id = $1 AND name = 'ORTEGA'
            """, poster_id)
            
            farer = await conn.fetchrow("""
                SELECT name, description, spotify
                FROM entities
                WHERE poster_id = $1 AND name = 'FARER'
            """, poster_id)
            
            print(f"\n🎯 ORTEGA:")
            if ortega:
                desc = ortega['description'] or ''
                print(f"   Description: {desc[:80]}...")
                if ortega['spotify']:
                    spotify_data = ortega['spotify'] if isinstance(ortega['spotify'], dict) else json.loads(ortega['spotify'])
                    print(f"   Spotify URL: {spotify_data.get('url', 'N/A')}")
                    
                    # Check if it's the correct metal band
                    if 'doom' in desc.lower() or 'sludge' in desc.lower() or 'metal' in desc.lower():
                        print(f"   ✅ Looks correct (mentions metal/doom/sludge)")
                    else:
                        print(f"   ⚠️  Description doesn't mention metal")
            else:
                print(f"   ✗ Not enriched")
            
            print(f"\n🎯 FARER:")
            if farer:
                desc = farer['description'] or ''
                print(f"   Description: {desc[:80]}...")
                if farer['spotify']:
                    spotify_data = farer['spotify'] if isinstance(farer['spotify'], dict) else json.loads(farer['spotify'])
                    print(f"   Spotify URL: {spotify_data.get('url', 'N/A')}")
                    
                    if 'doom' in desc.lower() or 'metal' in desc.lower():
                        print(f"   ✅ Looks correct (mentions metal/doom)")
                    elif 'watch' in desc.lower():
                        print(f"   ❌ Still got watch brand!")
                    else:
                        print(f"   ⚠️  Check description manually")
            else:
                print(f"   ✗ Not enriched or rejected (good if it prevented wrong match)")
        
        await conn.close()
    else:
        print(f"\n⚠️  No posters processed or enrichment failed")


if __name__ == "__main__":
    asyncio.run(main())
