#!/usr/bin/env python3
"""
Upload local poster images to GCS bucket.
Updates database file_path references to use GCS URIs.

Purpose:
    Migrates local poster images to Google Cloud Storage and updates
    database references to point to GCS URIs instead of local paths.

Usage:
    export DATABASE_URL_LOCAL="postgresql://postgres:postgres@localhost:5432/localpulse"
    python scripts/upload_local_posters_to_gcs.py
"""

import asyncio
import asyncpg
import os
import sys
from pathlib import Path
from google.cloud import storage

GCS_BUCKET = "localpulse-posters"
LOCAL_STORAGE_DIR = "storage/posters"

async def upload_posters():
    """
    Upload all local poster images to GCS and update database references.
    
    @raises ValueError: If DATABASE_URL_LOCAL is not set
    @raises Exception: If database connection fails
    """
    database_url = os.getenv('DATABASE_URL_LOCAL')
    if not database_url:
        raise ValueError("DATABASE_URL_LOCAL environment variable is required")
    
    print(f"🔌 Connecting to local database...")
    conn = await asyncpg.connect(database_url)
    
    try:
        # Get all posters with local file paths
        print(f"📋 Fetching posters with local file paths...")
        posters = await conn.fetch("""
            SELECT poster_id, file_path FROM posters
            WHERE file_path NOT LIKE 'gs://%'
        """)
        
        if not posters:
            print("✅ No local posters found - all already in GCS")
            return
        
        print(f"📦 Found {len(posters)} posters to upload")
        
        # Initialize GCS client
        print(f"☁️  Initializing GCS client for bucket: {GCS_BUCKET}")
        client = storage.Client()
        bucket = client.bucket(GCS_BUCKET)
        
        uploaded = 0
        skipped = 0
        errors = 0
        
        for poster in posters:
            poster_id = str(poster['poster_id'])
            local_path = poster['file_path']
            
            # Handle relative paths
            if not local_path.startswith('/'):
                # Try relative to project root
                local_path = Path(LOCAL_STORAGE_DIR) / local_path.replace('storage/posters/', '')
            
            local_path_obj = Path(local_path)
            
            if not local_path_obj.exists():
                print(f"  ⚠️  Skipping {poster_id}: file not found at {local_path}")
                skipped += 1
                continue
            
            try:
                # Determine GCS key - preserve directory structure
                # Extract filename from local path
                filename = local_path_obj.name
                
                # Use accepted/ directory structure
                gcs_key = f"storage/posters/accepted/{filename}"
                
                # Upload to GCS
                print(f"  📤 Uploading {poster_id}: {filename}...")
                blob = bucket.blob(gcs_key)
                blob.upload_from_filename(str(local_path_obj))
                
                gcs_uri = f"gs://{GCS_BUCKET}/{gcs_key}"
                
                # Update database
                await conn.execute(
                    "UPDATE posters SET file_path = $1 WHERE poster_id = $2",
                    gcs_uri, poster_id
                )
                
                print(f"  ✅ Uploaded {poster_id}: {gcs_uri}")
                uploaded += 1
                
            except Exception as e:
                print(f"  ❌ Error uploading {poster_id}: {e}")
                errors += 1
        
        print(f"\n📊 Summary:")
        print(f"  ✅ Uploaded: {uploaded}")
        print(f"  ⚠️  Skipped: {skipped}")
        print(f"  ❌ Errors: {errors}")
        print(f"  📦 Total: {len(posters)}")
        
    finally:
        await conn.close()
        print(f"\n✅ Done! Database connection closed")

if __name__ == '__main__':
    try:
        asyncio.run(upload_posters())
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
