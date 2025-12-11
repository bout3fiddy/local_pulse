#!/usr/bin/env python3
"""
Cleanup past events from production database and GCS.

Purpose:
    Delete all posters with events before Dec 11, 2025 from both database and GCS storage.

Usage:
    python scripts/db/cleanup_past_events.py [--dry-run]
"""

import asyncio
import asyncpg
import sys
import argparse
from google.cloud import secretmanager
from google.cloud import storage
import re

PROJECT_ID = "localpulse-469114"
GCS_BUCKET = "localpulse-posters"
CUTOFF_DATE = "2025-12-11"


def get_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    if '?host=/cloudsql/' in db_url:
        parts = db_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        return {
            'user': user,
            'password': password,
            'host': 'localhost',
            'port': 5433,
            'database': database
        }
    else:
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


def extract_gcs_path(file_path: str) -> tuple:
    """
    Extract GCS bucket and blob path from file_path.
    
    @param file_path: Can be gs:// URI or relative path
    @return: (bucket_name, blob_path) or None if not GCS path
    """
    if file_path.startswith('gs://'):
        parts = file_path.replace('gs://', '').split('/', 1)
        return parts[0], parts[1] if len(parts) > 1 else ''
    return None, None


async def cleanup_past_events(dry_run: bool = False):
    """Cleanup past events from database and GCS."""
    print("🔐 Fetching database credentials from Secret Manager...")
    db_url = get_database_url()
    conn_params = parse_database_url(db_url)
    
    print(f"🔌 Connecting to database: {conn_params['database']}@{conn_params['host']}:{conn_params['port']}")
    
    if dry_run:
        print("🔍 DRY RUN MODE - No changes will be made\n")
    
    try:
        conn = await asyncpg.connect(**conn_params)
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        print("\n💡 Make sure Cloud SQL Proxy is running:")
        print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:de-onderbuik-db --port 5433")
        sys.exit(1)
    
    try:
        # Get posters with past events
        print(f"\n📋 Finding posters with events before {CUTOFF_DATE}...")
        
        past_posters = await conn.fetch("""
            SELECT DISTINCT p.poster_id, p.file_path, e.title, e.event_datetime
            FROM posters p
            JOIN events e ON p.poster_id = e.poster_id
            WHERE e.event_datetime < $1
            ORDER BY e.event_datetime DESC
        """, CUTOFF_DATE)
        
        if not past_posters:
            print("✅ No past events found. Nothing to clean up.")
            return
        
        print(f"📊 Found {len(past_posters)} posters with past events")
        
        # Show what will be deleted
        print("\n📅 Posters to be deleted:")
        for i, row in enumerate(past_posters[:10], 1):
            print(f"   {i}. {row['title']} ({row['event_datetime']})")
        if len(past_posters) > 10:
            print(f"   ... and {len(past_posters) - 10} more")
        
        if dry_run:
            print("\n🔍 DRY RUN: Would delete these posters")
            return
        
        # Initialize GCS client
        print("\n☁️  Initializing GCS client...")
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(GCS_BUCKET)
        
        deleted_gcs = 0
        skipped_gcs = 0
        
        # Delete from GCS first
        print("\n🗑️  Deleting poster images from GCS...")
        for row in past_posters:
            file_path = row['file_path']
            bucket_name, blob_path = extract_gcs_path(file_path)
            
            if bucket_name and blob_path:
                try:
                    blob = bucket.blob(blob_path)
                    if blob.exists():
                        blob.delete()
                        deleted_gcs += 1
                        print(f"   ✅ Deleted: {blob_path}")
                    else:
                        skipped_gcs += 1
                        print(f"   ⚠️  Not found in GCS: {blob_path}")
                except Exception as e:
                    print(f"   ❌ Error deleting {blob_path}: {e}")
                    skipped_gcs += 1
            else:
                print(f"   ⚠️  Skipping non-GCS path: {file_path}")
                skipped_gcs += 1
        
        # Delete from database (CASCADE will handle related tables)
        print("\n🗑️  Deleting from database...")
        deleted_count = await conn.execute("""
            DELETE FROM posters p
            USING events e
            WHERE p.poster_id = e.poster_id
            AND e.event_datetime < $1
        """, CUTOFF_DATE)
        
        print(f"\n✅ Cleanup complete!")
        print(f"   Database: Deleted {deleted_count.split()[-1]} posters")
        print(f"   GCS: Deleted {deleted_gcs} files, skipped {skipped_gcs}")
        
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        raise
    finally:
        await conn.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Cleanup past events from production')
    parser.add_argument('--dry-run', action='store_true', help='Preview what will be deleted without making changes')
    args = parser.parse_args()
    
    try:
        asyncio.run(cleanup_past_events(dry_run=args.dry_run))
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
