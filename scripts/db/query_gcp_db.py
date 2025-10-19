#!/usr/bin/env python3
"""Quick query tool for GCP Cloud SQL"""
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
    
    @param database_url: PostgreSQL connection URL
    @type database_url: str
    @return: Connection parameters dict
    @rtype: dict
    """
    # Format: postgresql://user:password@host:port/database
    # or: postgresql://user:password@/database?host=/cloudsql/instance
    
    if '?host=/cloudsql/' in database_url:
        # Cloud SQL Unix socket format
        parts = database_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # Extract Cloud SQL instance from query string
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


async def query():
    """Query the database for poster statistics."""
    database_url = get_secret_from_gcp("DATABASE_URL")
    conn_params = parse_database_url(database_url)
    
    conn = await asyncpg.connect(**conn_params)
    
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

