#!/usr/bin/env python3
"""Run migrations on GCP Cloud SQL"""
import asyncio
import asyncpg
from pathlib import Path

async def run_migrations():
    # First connect to default postgres database to create our database
    conn = await asyncpg.connect(
        host='104.155.57.169',
        port=5432,
        user='postgres',
        password='D0D"u4r8c+/|MFdk',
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
        password='D0D"u4r8c+/|MFdk',
        database='de-onderbuik-db'
    )
    
    print("✅ Connected to de-onderbuik-db")
    
    migrations = [
        '001_initial_schema.sql',
        '004_add_sscd_embeddings_simple.sql',
        '005_add_status_field.sql'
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

if __name__ == '__main__':
    asyncio.run(run_migrations())

