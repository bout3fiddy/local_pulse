#!/usr/bin/env python3
"""Run migrations on GCP Cloud SQL"""
import asyncio
import asyncpg
import os
import sys
from pathlib import Path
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


async def drop_database():
    """Drop the database completely for fresh start."""
    database_url = get_secret_from_gcp("DATABASE_URL")
    conn_params = parse_database_url(database_url)
    
    # Connect to default postgres database to drop target database
    conn_params_postgres = conn_params.copy()
    conn_params_postgres['database'] = 'postgres'
    
    conn = await asyncpg.connect(**conn_params_postgres)
    
    print("🗑️  Dropping database de-onderbuik-db...")
    
    try:
        # Terminate existing connections
        await conn.execute("""
            SELECT pg_terminate_backend(pg_stat_activity.pid)
            FROM pg_stat_activity
            WHERE pg_stat_activity.datname = 'de-onderbuik-db'
            AND pid <> pg_backend_pid()
        """)
        
        # Drop database
        await conn.execute('DROP DATABASE IF EXISTS "de-onderbuik-db"')
        print("✅ Database dropped successfully")
    except Exception as e:
        print(f"⚠️  Drop failed: {e}")
    
    await conn.close()

async def run_migrations():
    """Run database migrations."""
    database_url = get_secret_from_gcp("DATABASE_URL")
    conn_params = parse_database_url(database_url)
    
    # First connect to default postgres database to create our database
    conn_params_postgres = conn_params.copy()
    conn_params_postgres['database'] = 'postgres'
    
    conn = await asyncpg.connect(**conn_params_postgres)
    
    print("✅ Connected to Cloud SQL")
    
    # Create database if it doesn't exist
    target_db = conn_params['database']
    try:
        await conn.execute(f'CREATE DATABASE "{target_db}"')
        print(f"✅ Created database: {target_db}")
    except Exception as e:
        if 'already exists' in str(e).lower():
            print("⚠️  Database already exists")
        else:
            print(f"❌ Failed to create database: {e}")
            raise
    
    await conn.close()
    
    # Now connect to the actual database
    conn = await asyncpg.connect(**conn_params)
    
    print(f"✅ Connected to {target_db}")
    
    migrations = [
        '001_initial_schema.sql',
        '002_add_google_places.sql',
        '003_add_spotify.sql',
        '004_add_sscd_embeddings_simple.sql',
        '005_add_status_field.sql',
        '006_add_provider_columns.sql',
        '007_remove_enriched_at.sql'
    ]
    
    for migration_file in migrations:
        path = Path('migrations') / migration_file
        print(f'\n📋 Running {migration_file}...')
        sql = path.read_text()
        
        try:
            await conn.execute(sql)
            print(f'✅ {migration_file} complete')
        except Exception as e:
            if 'already exists' in str(e).lower():
                print(f'⚠️  {migration_file} - already applied')
            else:
                print(f'❌ {migration_file} failed: {e}')
                raise
    
    # Verify tables
    tables = await conn.fetch("""
        SELECT tablename FROM pg_tables 
        WHERE schemaname = 'public' 
        ORDER BY tablename
    """)
    print(f'\n✅ Tables created: {[t["tablename"] for t in tables]}')
    
    await conn.close()

async def main():
    """Main entry point with optional database drop."""
    if '--drop' in sys.argv or '--reset' in sys.argv:
        confirm = input("⚠️  This will DROP the entire database! Type 'yes' to confirm: ")
        if confirm.lower() != 'yes':
            print("❌ Cancelled")
            return
        await drop_database()
    
    await run_migrations()

if __name__ == '__main__':
    asyncio.run(main())

