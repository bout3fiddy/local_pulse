#!/usr/bin/env python3
"""
Replace poster image in GCS and trigger re-enrichment.

Usage:
    python scripts/replace_image_and_reenrich.py <poster_id> <local_image_path>
    
Example:
    python scripts/replace_image_and_reenrich.py 86fc06c2-b9cc-4052-94d3-cc0204cc7482 images/new_images/patas.pollo_post_26_08_2025_15_49_043707732213867013118.jpg
"""

import asyncio
import asyncpg
import os
import sys
import json
from pathlib import Path
from google.cloud import storage
from google.cloud import secretmanager
import requests

PROJECT_ID = "localpulse-469114"
GCS_BUCKET = "localpulse-posters"
ENRICHMENT_URL = "https://enrichment-worker-adwymjh2pa-ew.a.run.app"


def get_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    # Handle Cloud SQL Unix socket format - use Cloud SQL Proxy on localhost:5433
    if '?host=/cloudsql/' in db_url:
        parts = db_url.split('?')[0]
        parts = parts.replace('postgresql://', '').replace('postgres://', '')
        user_pass, db_part = parts.split('@/')
        user, password = user_pass.split(':')
        database = db_part
        
        print(f"⚠️  Detected Cloud SQL Unix socket format")
        print(f"   Using Cloud SQL Proxy on localhost:5433")
        print(f"   Make sure Cloud SQL Proxy is running:")
        print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:de-onderbuik-db --port 5433")
        
        return {
            'user': user,
            'password': password,
            'host': 'localhost',
            'port': 5433,
            'database': database
        }
    else:
        # Standard format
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
            port = 5432
        
        return {
            'user': user,
            'password': password,
            'host': host,
            'port': int(port),
            'database': database
        }


async def replace_image_and_reenrich(poster_id: str, local_image_path: str):
    """Replace poster image in GCS and trigger re-enrichment."""
    print(f"🔄 Replacing image and re-enriching poster: {poster_id}")
    print(f"   Local image: {local_image_path}")
    
    # Get database connection
    print("\n📊 Step 1: Connecting to database...")
    db_url = get_database_url()
    conn_params = parse_database_url(db_url)
    conn = await asyncpg.connect(**conn_params)
    
    try:
        # Get current poster info
        print(f"\n📋 Step 2: Fetching poster info...")
        poster = await conn.fetchrow("""
            SELECT poster_id, file_path, status
            FROM posters
            WHERE poster_id = $1
        """, poster_id)
        
        if not poster:
            print(f"❌ Poster {poster_id} not found!")
            return
        
        current_file_path = poster['file_path']
        print(f"   Current file_path: {current_file_path}")
        print(f"   Current status: {poster['status']}")
        
        # Determine GCS key from current file_path or generate new one
        if current_file_path.startswith('gs://'):
            # Extract key from gs:// URI
            gcs_key = current_file_path.replace(f'gs://{GCS_BUCKET}/', '')
        else:
            # Generate new key based on filename
            filename = Path(local_image_path).name
            gcs_key = f"storage/posters/accepted/{filename}"
        
        print(f"\n📤 Step 3: Uploading new image to GCS...")
        print(f"   GCS key: {gcs_key}")
        
        # Upload to GCS
        client = storage.Client(project=PROJECT_ID)
        bucket = client.bucket(GCS_BUCKET)
        blob = bucket.blob(gcs_key)
        
        local_path = Path(local_image_path)
        if not local_path.exists():
            print(f"❌ Local image not found: {local_image_path}")
            return
        
        blob.upload_from_filename(str(local_path))
        gcs_uri = f"gs://{GCS_BUCKET}/{gcs_key}"
        print(f"   ✅ Uploaded: {gcs_uri}")
        
        # Update database file_path
        print(f"\n💾 Step 4: Updating database file_path...")
        await conn.execute("""
            UPDATE posters
            SET file_path = $1,
                status = 'pending_pre_enrichment',
                vision_status = 'pending_vision',
                vision_completed_at = NULL,
                enriched_at = NULL
            WHERE poster_id = $2
        """, gcs_uri, poster_id)
        print(f"   ✅ Updated file_path and reset status")
        
        # Clear existing enrichment data
        print(f"\n🧹 Step 5: Clearing existing enrichment data...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        print(f"   ✅ Cleared vision_analysis, entities, and events")
        
        # Trigger Stage 2: Pre-enrichment
        print(f"\n🚀 Step 6: Triggering Stage 2 (pre-enrichment)...")
        response = requests.post(
            f"{ENRICHMENT_URL}/pre-enrich",
            json={"poster_id": poster_id},
            timeout=300
        )
        response.raise_for_status()
        result = response.json()
        
        if result.get('status') == 'success':
            print(f"   ✅ Pre-enrichment completed")
            if 'processing_time' in result:
                print(f"   ⏱️  Processing time: {result['processing_time']:.2f}s")
        else:
            print(f"   ❌ Pre-enrichment failed: {result}")
            return
        
        # Trigger Stage 3: Deep enrichment
        print(f"\n🚀 Step 7: Triggering Stage 3 (deep-enrichment)...")
        response = requests.post(
            f"{ENRICHMENT_URL}/deep-enrich",
            json={"poster_id": poster_id},
            timeout=300
        )
        response.raise_for_status()
        result = response.json()
        
        if result.get('status') == 'success':
            print(f"   ✅ Deep-enrichment completed")
            if 'entities_enriched' in result:
                print(f"   📊 Entities enriched: {result['entities_enriched']}")
            if 'processing_time' in result:
                print(f"   ⏱️  Processing time: {result['processing_time']:.2f}s")
        else:
            print(f"   ❌ Deep-enrichment failed: {result}")
            return
        
        print(f"\n✅ Complete! Poster {poster_id} has been re-enriched.")
        print(f"   View at: https://www.localpulse.nl/#{poster_id}")
        
    finally:
        await conn.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: python scripts/replace_image_and_reenrich.py <poster_id> <local_image_path>")
        sys.exit(1)
    
    poster_id = sys.argv[1]
    local_image_path = sys.argv[2]
    
    asyncio.run(replace_image_and_reenrich(poster_id, local_image_path))


if __name__ == '__main__':
    main()
