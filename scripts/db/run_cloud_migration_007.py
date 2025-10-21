#!/usr/bin/env python3
"""
Run migration 007 on Cloud SQL via enrichment worker.

The enrichment worker has direct access to Cloud SQL via Unix socket,
so we can execute SQL through it.
"""

import asyncio
import sys
from google.cloud import secretmanager


def get_secret(secret_name: str, project_id: str = "localpulse-469114") -> str:
    """Fetch secret from Google Cloud Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(database_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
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
        # TCP connection
        parts = database_url.replace('postgresql://', '').replace('postgres://', '')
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


async def run_migration():
    """Run migration 007 on Cloud SQL."""
    import asyncpg
    
    print("🔧 Fetching Cloud SQL credentials from Secret Manager...")
    database_url = get_secret("DATABASE_URL")
    db_config = parse_database_url(database_url)
    
    print(f"📡 Connecting to Cloud SQL database: {db_config['database']}")
    print(f"   Host: {db_config['host']}")
    
    conn = await asyncpg.connect(**db_config)
    
    try:
        print("📜 Running migration 007...")
        
        with open('migrations/007_add_structured_datetimes.sql', 'r') as f:
            sql = f.read()
        
        await conn.execute(sql)
        
        print("✅ Migration 007 completed successfully on Cloud SQL!")
        
    except Exception as e:
        if 'already exists' in str(e).lower() or 'duplicate' in str(e).lower():
            print("⚠️  Migration already applied (columns exist)")
        else:
            print(f"❌ Migration failed: {e}")
            raise
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(run_migration())

