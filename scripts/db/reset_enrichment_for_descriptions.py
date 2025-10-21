#!/usr/bin/env python3
"""
Reset Enrichment for New Description Enhancement

Purpose:
    Clear enrichment data and reset posters to pending_enrichment
    so they can be re-enriched with the new description synthesis.
"""
import asyncio
import asyncpg
from typing import Optional

from google.cloud import secretmanager


def get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.
    
    @param secret_name: Name of the secret in Secret Manager
    @type secret_name: str
    @param project_id: GCP project ID
    @type project_id: str
    @return: Secret value or None if not found
    @rtype: Optional[str]
    """
    try:
        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
        
        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")
        
        print(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value
        
    except Exception as e:
        print(f"❌ Failed to load secret '{secret_name}' from Secret Manager: {e}")
        raise


def parse_database_url(database_url: str) -> dict:
    """
    Parse DATABASE_URL into connection parameters.
    
    @param database_url: PostgreSQL connection string
    @type database_url: str
    @return: Connection parameters dict
    @rtype: dict
    """
    if '?host=/cloudsql/' in database_url:
        # Cloud SQL Unix socket format
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        socket_path = database_url.split('?host=')[1]
        
        return {
            'user': user,
            'password': password,
            'database': database,
            'host': socket_path
        }
    else:
        # Standard TCP connection format
        parts = database_url.replace('postgresql://', '').replace('postgres://', '')
        user_pass, rest = parts.split('@')
        user, password = user_pass.split(':')
        
        if '/' in rest:
            host_port, database = rest.split('/')
        else:
            host_port = rest
            database = 'postgres'
        
        if ':' in host_port:
            host, port = host_port.split(':')
        else:
            host = host_port
            port = '5432'
        
        return {
            'user': user,
            'password': password,
            'host': host,
            'port': int(port),
            'database': database
        }


async def reset_enrichment():
    """
    Reset enrichment data and trigger reprocessing.
    
    @rtype: None
    """
    database_url = get_secret_from_gcp("DATABASE_URL")
    conn_params = parse_database_url(database_url)
    
    print(f"\n🔗 Connecting to Cloud SQL database...")
    conn = await asyncpg.connect(**conn_params)
    
    try:
        # Check current state
        poster_stats = await conn.fetchrow("""
            SELECT 
                COUNT(*) as total,
                COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
                COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending
            FROM posters
        """)
        
        print(f"\n📊 Current state:")
        print(f"   Total posters: {poster_stats['total']}")
        print(f"   Enriched: {poster_stats['enriched']}")
        print(f"   Pending enrichment: {poster_stats['pending']}")
        
        entity_count = await conn.fetchval("SELECT COUNT(*) FROM entities")
        event_count = await conn.fetchval("SELECT COUNT(*) FROM events")
        
        print(f"\n📋 Current enrichment data:")
        print(f"   Entities: {entity_count}")
        print(f"   Events: {event_count}")
        
        # Confirm before proceeding
        print(f"\n⚠️  This will:")
        print(f"   - Delete {entity_count} entities")
        print(f"   - Delete {event_count} events")
        print(f"   - Reset {poster_stats['enriched']} posters to pending_enrichment")
        print(f"\n✅ Proceeding with reset...")
        
        # Run reset script
        await conn.execute("DELETE FROM entities")
        print(f"   ✓ Deleted entities")
        
        await conn.execute("DELETE FROM events")
        print(f"   ✓ Deleted events")
        
        await conn.execute("DELETE FROM enrichment_cache")
        print(f"   ✓ Cleared enrichment cache")
        
        updated = await conn.execute("""
            UPDATE posters
            SET status = 'pending_enrichment',
                enriched_at = NULL,
                failed_reason = NULL
        """)
        print(f"   ✓ Reset poster statuses")
        
        # Verify new state
        new_stats = await conn.fetchrow("""
            SELECT 
                COUNT(*) FILTER (WHERE status = 'enriched') as enriched,
                COUNT(*) FILTER (WHERE status = 'pending_enrichment') as pending
            FROM posters
        """)
        
        print(f"\n✅ Reset complete!")
        print(f"   Posters pending enrichment: {new_stats['pending']}")
        print(f"   Posters enriched: {new_stats['enriched']}")
        print(f"\n🚀 Enrichment worker will now process all posters with new description enhancement")
        
    finally:
        await conn.close()


if __name__ == '__main__':
    asyncio.run(reset_enrichment())

