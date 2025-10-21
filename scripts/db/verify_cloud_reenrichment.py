#!/usr/bin/env python3
"""Verify Cloud SQL re-enrichment results with new schema."""

import asyncio
from google.cloud import secretmanager


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Google Cloud Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(database_url: str) -> dict:
    """Parse DATABASE_URL."""
    if '?host=/cloudsql/' in database_url:
        parts = database_url.split('?')[0].replace('postgresql://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        socket_path = database_url.split('?host=')[1]
        
        return {
            'user': user,
            'password': password,
            'database': db_part,
            'host': socket_path
        }
    else:
        parts = database_url.replace('postgresql://', '')
        user_pass, rest = parts.split('@')
        user, password = user_pass.split(':')
        host_port, database = rest.split('/')
        host, port = host_port.split(':') if ':' in host_port else (host_port, '5432')
        
        return {
            'user': user,
            'password': password,
            'host': host,
            'port': int(port),
            'database': database
        }


async def verify_reenrichment():
    """Verify re-enrichment results in Cloud SQL."""
    import asyncpg
    
    print("🔧 Connecting to Cloud SQL...")
    database_url = get_secret("DATABASE_URL")
    db_config = parse_database_url(database_url)
    
    # This will fail without Cloud SQL proxy, but let's try anyway
    try:
        conn = await asyncpg.connect(**db_config)
    except Exception as e:
        print(f"❌ Cannot connect without Cloud SQL proxy: {e}")
        print("\nAlternative: Check via enrichment worker logs or GCP Console")
        return
    
    try:
        # Check poster stats
        print("\n📊 Poster Statistics:")
        stats = await conn.fetchrow("""
            SELECT 
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending,
                COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
                COUNT(*) FILTER (WHERE atmosphere_tags IS NOT NULL) as with_atmosphere_tags,
                COUNT(*) FILTER (WHERE audience_tags IS NOT NULL) as with_audience_tags
            FROM posters
        """)
        
        print(f"   Total: {stats['total']}")
        print(f"   Pending: {stats['pending']}")
        print(f"   Enriched: {stats['enriched']}")
        print(f"   With atmosphere_tags: {stats['with_atmosphere_tags']}")
        print(f"   With audience_tags: {stats['with_audience_tags']}")
        
        # Check events with datetimes
        print("\n📅 Events with Structured Datetimes:")
        event_stats = await conn.fetchrow("""
            SELECT 
                COUNT(*) as total_events,
                COUNT(*) FILTER (WHERE event_datetime IS NOT NULL) as with_datetime,
                COUNT(*) FILTER (WHERE event_datetimes IS NOT NULL) as with_datetimes_array
            FROM events
        """)
        
        print(f"   Total events: {event_stats['total_events']}")
        print(f"   With event_datetime: {event_stats['with_datetime']}")
        print(f"   With datetimes array: {event_stats['with_datetimes_array']}")
        
        # Check entity confidence distribution
        print("\n🎯 Entity Confidence Distribution:")
        conf_stats = await conn.fetch("""
            SELECT 
                CASE 
                    WHEN confidence >= 0.95 THEN '0.95-1.00'
                    WHEN confidence >= 0.90 THEN '0.90-0.95'
                    WHEN confidence >= 0.80 THEN '0.80-0.90'
                    WHEN confidence >= 0.70 THEN '0.70-0.80'
                    ELSE '<0.70'
                END as confidence_range,
                COUNT(*) as entity_count
            FROM entities
            GROUP BY confidence_range
            ORDER BY confidence_range DESC
        """)
        
        for stat in conf_stats:
            print(f"   {stat['confidence_range']}: {stat['entity_count']} entities")
        
        # Sample enriched events
        print("\n📋 Sample Enriched Events:")
        events = await conn.fetch("""
            SELECT 
                e.title,
                e.event_datetime,
                array_length(p.atmosphere_tags, 1) as num_atmosphere_tags,
                array_length(p.audience_tags, 1) as num_audience_tags,
                COUNT(ent.entity_id) as entity_count
            FROM events e
            JOIN posters p ON e.poster_id = p.poster_id
            LEFT JOIN entities ent ON p.poster_id = ent.poster_id AND ent.confidence >= 0.90
            WHERE e.event_datetime IS NOT NULL
            GROUP BY e.event_id, e.title, e.event_datetime, p.atmosphere_tags, p.audience_tags
            ORDER BY e.event_datetime DESC
            LIMIT 5
        """)
        
        for i, event in enumerate(events, 1):
            print(f"\n{i}. {event['title']}")
            print(f"   📅 Datetime: {event['event_datetime']}")
            print(f"   🏷️  Atmosphere tags: {event['num_atmosphere_tags'] or 0}")
            print(f"   👥 Audience tags: {event['num_audience_tags'] or 0}")
            print(f"   🎯 Entities (conf>=0.90): {event['entity_count']}")
        
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(verify_reenrichment())

