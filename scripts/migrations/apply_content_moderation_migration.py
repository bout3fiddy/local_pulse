#!/usr/bin/env python3
"""
Apply content moderation migration to Cloud SQL.

Adds is_safe, rejection_reason, and rejection_details columns to vision_analysis table.
"""

import asyncio
import asyncpg
import os
import sys
from google.cloud import secretmanager
import re

PROJECT_ID = "localpulse-469114"


def get_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    # Handle Cloud SQL Unix socket format: postgresql://user:pass@/db?host=/cloudsql/...
    if '?host=/cloudsql/' in db_url:
        parts = db_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        # For local execution, use Cloud SQL Proxy on localhost:5433
        # Extract instance name for reference
        socket_path = db_url.split('?host=')[1]
        instance_name = socket_path.replace('/cloudsql/', '')
        
        print(f"⚠️  Detected Cloud SQL Unix socket format")
        print(f"   Using Cloud SQL Proxy on localhost:5433")
        print(f"   Instance: {instance_name}")
        print(f"   Make sure Cloud SQL Proxy is running: cloud-sql-proxy {instance_name} --port 5433")
        
        return {
            'user': user,
            'password': password,
            'host': 'localhost',
            'port': 5433,
            'database': database
        }
    else:
        # Standard TCP connection format
        parts = db_url.replace('postgresql://', '').replace('postgres://', '')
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


async def apply_migration():
    """Apply content moderation migration."""
    print("🔐 Fetching database credentials from Secret Manager...")
    db_url = get_database_url()
    conn_params = parse_database_url(db_url)
    
    print(f"🔌 Connecting to database: {conn_params['database']}@{conn_params['host']}")
    
    conn = await asyncpg.connect(**conn_params)
    
    try:
        # Check if column already exists
        exists = await conn.fetchval("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name = 'vision_analysis' 
                AND column_name = 'is_safe'
            )
        """)
        
        if exists:
            print("✅ Column 'is_safe' already exists in vision_analysis table")
            return
        
        print("📦 Applying content moderation migration...")
        
        # Add moderation columns
        await conn.execute("""
            ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS is_safe BOOLEAN DEFAULT true;
        """)
        print("  ✅ Added is_safe column")
        
        await conn.execute("""
            ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_reason TEXT;
        """)
        print("  ✅ Added rejection_reason column")
        
        await conn.execute("""
            ALTER TABLE vision_analysis ADD COLUMN IF NOT EXISTS rejection_details TEXT;
        """)
        print("  ✅ Added rejection_details column")
        
        # Create index
        await conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_vision_analysis_is_safe 
            ON vision_analysis(is_safe) WHERE is_safe = false;
        """)
        print("  ✅ Created index on is_safe")
        
        print("\n✅ Content moderation migration completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        raise
    finally:
        await conn.close()


if __name__ == '__main__':
    try:
        asyncio.run(apply_migration())
    except Exception as e:
        print(f"❌ Migration failed: {e}", file=sys.stderr)
        sys.exit(1)
