#!/usr/bin/env python3
"""Quick query tool for GCP Cloud SQL"""
import asyncio
import asyncpg

async def query():
    conn = await asyncpg.connect(
        host='104.155.57.169',
        user='postgres',
        password='LocalPulse_2025_Secure',
        database='de-onderbuik-db'
    )
    
    # Get poster stats
    stats = await conn.fetchrow("""
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending,
            COUNT(*) FILTER (WHERE status = 'enriched') as enriched
        FROM posters
    """)
    print(f"\n📊 Posters: {stats['total']} total, {stats['pending']} pending, {stats['enriched']} enriched")
    
    # Get latest enriched poster
    enriched = await conn.fetchrow("""
        SELECT poster_id, file_path, overall_theme, enriched_at
        FROM posters
        WHERE status = 'enriched'
        ORDER BY enriched_at DESC
        LIMIT 1
    """)
    
    if enriched:
        print(f"\n✅ Latest enriched poster:")
        print(f"   ID: {enriched['poster_id']}")
        print(f"   File: {enriched['file_path']}")
        print(f"   Theme: {enriched['overall_theme']}")
        print(f"   Enriched at: {enriched['enriched_at']}")
        
        # Get entities for this poster
        entities = await conn.fetch("""
            SELECT name, entity_type, confidence
            FROM entities
            WHERE poster_id = $1
            ORDER BY confidence DESC
            LIMIT 5
        """, enriched['poster_id'])
        
        if entities:
            print(f"\n   Entities ({len(entities)}):")
            for e in entities:
                print(f"     - {e['name']} ({e['entity_type']}) - {e['confidence']:.2f}")
    else:
        print("\n⚠️  No enriched posters found yet")
    
    await conn.close()

if __name__ == '__main__':
    asyncio.run(query())

