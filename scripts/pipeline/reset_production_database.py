#!/usr/bin/env python3
"""
Reset Production Database & Populate from GCS

Purpose:
    1. Drop all tables
    2. Run all migrations (001-011)
    3. Scan GCS bucket for poster images
    4. Create poster records with pending_vision status
    5. Report statistics
"""

import asyncio
import sys
from pathlib import Path
from typing import List

import asyncpg
from google.cloud import secretmanager, storage

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


async def get_db_connection():
    """Get production database connection via Cloud SQL Proxy."""
    # Get password from Secret Manager
    client = secretmanager.SecretManagerServiceClient()
    name = 'projects/localpulse-469114/secrets/DATABASE_URL/versions/latest'
    response = client.access_secret_version(request={'name': name})
    database_url = response.payload.data.decode('UTF-8')
    password = database_url.split(':')[2].split('@')[0]
    
    # Connect via Cloud SQL Proxy (localhost:5433)
    conn = await asyncpg.connect(
        host='localhost',
        port=5433,
        user='postgres',
        password=password,
        database='de_onderbuik_db',
        timeout=30,
        command_timeout=120
    )
    
    return conn


async def drop_all_tables(conn):
    """Drop all existing tables."""
    print('🗑️  STEP 1: Dropping all tables...')
    print('='*80)
    
    tables = ['entities', 'events', 'vision_analysis', 'enrichment_cache', 'posters']
    
    for table in tables:
        await conn.execute(f'DROP TABLE IF EXISTS {table} CASCADE')
        print(f'✅ Dropped: {table}')
    
    print()


async def run_all_migrations(conn):
    """Run all migrations from 001 to 011."""
    print('🔨 STEP 2: Running all migrations (001-011)...')
    print('='*80)
    
    migrations_dir = PROJECT_ROOT / 'migrations'
    migrations = sorted(migrations_dir.glob('[0-9]*.sql'))
    
    for migration_file in migrations:
        migration_name = migration_file.name
        
        # Skip the comprehensive reset script
        if 'RESET' in migration_name:
            continue
        
        print(f'Running {migration_name}...')
        
        with open(migration_file, 'r') as f:
            sql = f.read()
        
        try:
            await conn.execute(sql)
            print(f'✅ {migration_name}')
        except Exception as e:
            if 'already exists' in str(e).lower():
                print(f'⚠️  {migration_name} (already exists)')
            else:
                print(f'❌ {migration_name}: {e}')
                raise
    
    print()


async def verify_schema(conn):
    """Verify schema is correct."""
    print('✅ STEP 3: Verifying schema...')
    print('='*80)
    
    # Check tables
    tables = await conn.fetch("""
        SELECT table_name FROM information_schema.tables 
        WHERE table_schema = 'public'
        ORDER BY table_name
    """)
    
    table_names = [t['table_name'] for t in tables]
    print(f'Tables created: {", ".join(table_names)}')
    
    # Check critical columns
    website_content_posters = await conn.fetchval("""
        SELECT column_name FROM information_schema.columns 
        WHERE table_name='posters' AND column_name='website_content'
    """)
    
    website_content_vision = await conn.fetchval("""
        SELECT column_name FROM information_schema.columns 
        WHERE table_name='vision_analysis' AND column_name='website_content'
    """)
    
    print(f'\n✅ posters.website_content: {website_content_posters}')
    print(f'✅ vision_analysis.website_content: {website_content_vision}')
    
    if not website_content_posters or not website_content_vision:
        raise Exception('website_content columns not found!')
    
    print()


async def scan_gcs_bucket() -> List[str]:
    """Scan GCS bucket for all poster images."""
    print('📦 STEP 4: Scanning GCS bucket for posters...')
    print('='*80)
    
    storage_client = storage.Client()
    bucket = storage_client.bucket('localpulse-posters')
    
    # List all blobs in accepted folder
    blobs = list(bucket.list_blobs(prefix='storage/posters/accepted/'))
    
    poster_paths = [f'gs://localpulse-posters/{blob.name}' for blob in blobs 
                    if blob.name.endswith(('.jpg', '.jpeg', '.png'))]
    
    print(f'Found {len(poster_paths)} poster images in GCS')
    
    # Show first 5
    print('\nSample posters:')
    for path in poster_paths[:5]:
        print(f'  {path}')
    
    if len(poster_paths) > 5:
        print(f'  ... and {len(poster_paths) - 5} more')
    
    print()
    return poster_paths


async def create_poster_records(conn, poster_paths: List[str]):
    """Create poster records for all GCS images."""
    print('📝 STEP 5: Creating poster records...')
    print('='*80)
    
    import hashlib
    from datetime import datetime, timedelta
    
    created = 0
    skipped = 0
    
    for gcs_path in poster_paths:
        # Generate text hash from filename
        filename = gcs_path.split('/')[-1]
        text_hash = hashlib.md5(filename.encode()).hexdigest()
        
        try:
            await conn.execute("""
                INSERT INTO posters (
                    text_hash, file_path, processing_date, total_processing_time,
                    vision_model, enrichment_providers, status, vision_status
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                ON CONFLICT (text_hash) DO NOTHING
            """,
                text_hash,
                gcs_path,
                datetime.now(),
                timedelta(seconds=0),
                'pending',
                [],
                'pending_enrichment',
                'pending_vision'
            )
            created += 1
            
            if created % 10 == 0:
                print(f'  Created {created}/{len(poster_paths)} records...')
                
        except Exception as e:
            print(f'  Skipped {filename}: {e}')
            skipped += 1
    
    print(f'\n✅ Created {created} poster records')
    if skipped > 0:
        print(f'⚠️  Skipped {skipped} (duplicates or errors)')
    
    # Verify
    pending_vision = await conn.fetchval("""
        SELECT COUNT(*) FROM posters WHERE vision_status = 'pending_vision'
    """)
    
    print(f'\n📊 Posters ready for vision processing: {pending_vision}')
    print()


async def main():
    """Main execution function."""
    try:
        print('Connecting to production database...')
        conn = await get_db_connection()
        print('✅ Connected!')
        print()
        
        try:
            # Step 1: Drop tables
            await drop_all_tables(conn)
            
            # Step 2: Run migrations
            await run_all_migrations(conn)
            
            # Step 3: Verify schema
            await verify_schema(conn)
            
            # Step 4: Scan GCS
            poster_paths = await scan_gcs_bucket()
            
            if not poster_paths:
                print('⚠️  No posters found in GCS bucket')
                return
            
            # Step 5: Create records
            await create_poster_records(conn, poster_paths)
            
            print('='*80)
            print('✅ PRODUCTION DATABASE RESET COMPLETE')
            print('='*80)
            print()
            print(f'📊 Summary:')
            print(f'   - Tables: Dropped and recreated')
            print(f'   - Migrations: 001-011 applied')
            print(f'   - Posters: {len(poster_paths)} ready for processing')
            print()
            print('Next: Run the shell script to trigger vision + enrichment')
            
        finally:
            await conn.close()
            
    except Exception as e:
        print(f'\n❌ Error: {e}', file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    asyncio.run(main())

