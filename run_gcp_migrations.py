#!/usr/bin/env python3
"""Run migrations on GCP Cloud SQL"""
import asyncio
import asyncpg
import sys
from pathlib import Path

async def drop_database():
    """Drop the database completely for fresh start."""
    conn = await asyncpg.connect(
        host='104.155.57.169',
        port=5432,
        user='postgres',
        password='LocalPulse_2025_Secure',
        database='postgres'
    )
    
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
    # First connect to default postgres database to create our database
    conn = await asyncpg.connect(
        host='104.155.57.169',
        port=5432,
        user='postgres',
        password='LocalPulse_2025_Secure',
        database='postgres'
    )
    
    print("✅ Connected to Cloud SQL")
    
    # Create database if it doesn't exist
    try:
        await conn.execute('CREATE DATABASE "de-onderbuik-db"')
        print("✅ Created database: de-onderbuik-db")
    except Exception as e:
        if 'already exists' in str(e).lower():
            print("⚠️  Database already exists")
        else:
            raise
    
    await conn.close()
    
    # Now connect to the actual database
    conn = await asyncpg.connect(
        host='104.155.57.169',
        port=5432,
        user='postgres',
        password='LocalPulse_2025_Secure',
        database='de-onderbuik-db'
    )
    
    print("✅ Connected to de-onderbuik-db")
    
    migrations = [
        '001_initial_schema.sql',
        '002_add_google_places.sql',
        '003_add_spotify.sql',
        '004_add_sscd_embeddings_simple.sql',
        '005_add_status_field.sql',
        '006_add_provider_columns.sql'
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

