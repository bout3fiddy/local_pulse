#!/usr/bin/env python3
"""
Export local posters for production import.

Purpose:
    1. Upload local poster images to GCS
    2. Generate SQL INSERT statements with GCS paths
    3. Output SQL file that can be run in Cloud SQL Console

Usage:
    export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    python3 scripts/export_local_for_production.py [--dry-run]
"""

import asyncio
import asyncpg
import sys
import argparse
import os
from pathlib import Path
from google.cloud import storage
import json
from datetime import datetime

GCS_BUCKET = "localpulse-posters"
OUTPUT_SQL_FILE = "local_posters_for_production.sql"


async def export_posters(dry_run: bool = False):
    """Export local posters for production."""
    local_db_url = os.getenv('DATABASE_URL_LOCAL')
    if not local_db_url:
        print("❌ DATABASE_URL_LOCAL environment variable required")
        print("   export DATABASE_URL_LOCAL='postgresql://swadhinnanda@localhost:5432/de_onderbuik_db'")
        sys.exit(1)
    
    if dry_run:
        print("🔍 DRY RUN MODE - No changes will be made\n")
    
    # Connect to local database
    print(f"🔌 Connecting to local database...")
    local_conn = await asyncpg.connect(local_db_url)
    
    try:
        # Get all enriched posters from local DB (only columns that exist)
        print("\n📋 Fetching posters from local database...")
        local_posters = await local_conn.fetch("""
            SELECT 
                poster_id, text_hash, file_path, processing_date, total_processing_time,
                vision_model, enrichment_providers, extracted_text, word_count,
                ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                visual_style, target_audience, atmosphere, notable_clues, poster_text,
                website_url, website_source, website_content, sscd_embedding,
                embedding_model, embedding_extracted_at, perceptual_hash, status,
                enriched_at, vision_status, vision_completed_at,
                atmosphere_tags, audience_tags, created_at, updated_at,
                COALESCE(user_provided_url, NULL) as user_provided_url,
                location_hint, extra_context, ticketing_url,
                region, context_doc, venue_data, user_provided_urls
            FROM posters
            WHERE status = 'enriched'
            ORDER BY created_at DESC
        """)
        
        if not local_posters:
            print("✅ No enriched posters found in local database")
            return
        
        print(f"📊 Found {len(local_posters)} enriched posters")
        
        # Initialize GCS client
        if not dry_run:
            print("\n☁️  Initializing GCS client...")
            gcs_client = storage.Client()
            bucket = gcs_client.bucket(GCS_BUCKET)
        
        uploaded = 0
        skipped = 0
        sql_statements = []
        
        for poster in local_posters:
            poster_id = str(poster['poster_id'])
            local_path = poster['file_path']
            
            # Skip if already in GCS
            if local_path.startswith('gs://'):
                print(f"  ⏭️  Skipping {poster_id}: already in GCS")
                skipped += 1
                continue
            
            # Handle relative paths
            if not local_path.startswith('/'):
                local_path = Path(os.getenv('POSTER_STORAGE_DIR', 'storage/posters')) / local_path.replace('storage/posters/', '')
            
            local_path_obj = Path(local_path)
            
            if not local_path_obj.exists():
                print(f"  ⚠️  Skipping {poster_id}: file not found at {local_path}")
                skipped += 1
                continue
            
            if dry_run:
                print(f"  🔍 Would upload: {poster_id} -> {local_path_obj.name}")
                continue
            
            # Upload to GCS
            filename = local_path_obj.name
            gcs_key = f"storage/posters/accepted/{filename}"
            gcs_uri = f"gs://{GCS_BUCKET}/{gcs_key}"
            
            try:
                print(f"  📤 Uploading {poster_id}: {filename}...")
                blob = bucket.blob(gcs_key)
                blob.upload_from_filename(str(local_path_obj))
                uploaded += 1
                print(f"     ✅ Uploaded: {gcs_uri}")
            except Exception as e:
                print(f"     ❌ Upload failed: {e}")
                skipped += 1
                continue
            
            # Generate SQL INSERT statement
            # Escape values for SQL
            def escape_sql(value):
                if value is None:
                    return 'NULL'
                elif isinstance(value, bool):
                    return 'TRUE' if value else 'FALSE'
                elif isinstance(value, (int, float)):
                    return str(value)
                elif isinstance(value, str):
                    # Escape single quotes by doubling them
                    escaped = value.replace("'", "''")
                    return f"'{escaped}'"
                elif isinstance(value, (list, tuple)):
                    if not value:
                        return "'{}'"
                    # Handle arrays
                    escaped_items = [escape_sql(item) for item in value]
                    return f"ARRAY[{', '.join(escaped_items)}]"
                elif isinstance(value, dict):
                    json_str = json.dumps(value)
                    escaped = json_str.replace("'", "''")
                    return f"'{escaped}'::jsonb"
                elif isinstance(value, datetime):
                    return f"'{value.isoformat()}'::timestamptz"
                else:
                    str_val = str(value)
                    escaped = str_val.replace("'", "''")
                    return f"'{escaped}'"
            
            # Convert sscd_embedding
            sscd_embedding = poster['sscd_embedding']
            if sscd_embedding:
                if isinstance(sscd_embedding, (list, tuple)):
                    sscd_embedding_sql = f"ARRAY[{', '.join(map(str, sscd_embedding))}]"
                else:
                    sscd_embedding_sql = 'NULL'
            else:
                sscd_embedding_sql = 'NULL'
            
            sql = f"""
INSERT INTO posters (
    poster_id, text_hash, file_path, processing_date, total_processing_time,
    vision_model, enrichment_providers, extracted_text, word_count,
    ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
    visual_style, target_audience, atmosphere, notable_clues, poster_text,
    website_url, website_source, website_content, sscd_embedding,
    embedding_model, embedding_extracted_at, perceptual_hash, status,
    enriched_at, vision_status, vision_completed_at,
    atmosphere_tags, audience_tags, created_at, updated_at,
    user_provided_url, location_hint, extra_context, ticketing_url,
    region, context_doc, venue_data, user_provided_urls
) VALUES (
    '{poster_id}',
    {escape_sql(poster['text_hash'])},
    '{gcs_uri}',
    {escape_sql(poster['processing_date'])},
    {escape_sql(poster['total_processing_time'])},
    {escape_sql(poster['vision_model'])},
    {escape_sql(poster['enrichment_providers'])},
    {escape_sql(poster['extracted_text'])},
    {escape_sql(poster['word_count'])},
    {escape_sql(poster['ocr_confidence'])},
    {escape_sql(poster['ocr_processing_time'])},
    {escape_sql(poster['ocr_strategy'])},
    {escape_sql(poster['overall_theme'])},
    {escape_sql(poster['visual_style'])},
    {escape_sql(poster['target_audience'])},
    {escape_sql(poster['atmosphere'])},
    {escape_sql(poster['notable_clues'])},
    {escape_sql(poster['poster_text'])},
    {escape_sql(poster['website_url'])},
    {escape_sql(poster['website_source'])},
    {escape_sql(poster['website_content'])},
    {sscd_embedding_sql},
    {escape_sql(poster['embedding_model'])},
    {escape_sql(poster['embedding_extracted_at'])},
    {escape_sql(poster['perceptual_hash'])},
    'pending_pre_enrichment',
    {escape_sql(poster['enriched_at'])},
    {escape_sql(poster['vision_status'])},
    {escape_sql(poster['vision_completed_at'])},
    {escape_sql(poster['atmosphere_tags'])},
    {escape_sql(poster['audience_tags'])},
    {escape_sql(poster['created_at'])},
    {escape_sql(poster['updated_at'])},
    {escape_sql(poster.get('user_provided_url'))},
    {escape_sql(poster['location_hint'])},
    {escape_sql(poster['extra_context'])},
    {escape_sql(poster['ticketing_url'])},
    {escape_sql(poster['region'])},
    {escape_sql(poster['context_doc'])},
    {escape_sql(poster['venue_data'])},
    {escape_sql(poster['user_provided_urls'])}
)
ON CONFLICT (poster_id) DO UPDATE SET
    file_path = EXCLUDED.file_path,
    status = 'pending_pre_enrichment',
    updated_at = NOW();
"""
            sql_statements.append(sql)
        
        # Write SQL file
        if sql_statements:
            with open(OUTPUT_SQL_FILE, 'w') as f:
                f.write("-- ============================================================================\n")
                f.write("-- Import Local Posters to Production\n")
                f.write(f"-- Generated: {datetime.now().isoformat()}\n")
                f.write(f"-- Total posters: {len(sql_statements)}\n")
                f.write("-- ============================================================================\n\n")
                f.write("\n".join(sql_statements))
            
            print(f"\n📊 Summary:")
            print(f"   ✅ Uploaded to GCS: {uploaded}")
            print(f"   ⏭️  Skipped: {skipped}")
            print(f"   📦 Total: {len(local_posters)}")
            print(f"\n📄 SQL file generated: {OUTPUT_SQL_FILE}")
            print(f"\n📋 Next steps:")
            print(f"   1. Review {OUTPUT_SQL_FILE}")
            print(f"   2. Run it in Cloud SQL Console:")
            print(f"      https://console.cloud.google.com/sql/instances/de-onderbuik-db/databases?project=localpulse-469114")
            print(f"   3. Trigger enrichment:")
            print(f"      ./scripts/trigger_reenrichment.sh")
        else:
            print("\n⚠️  No posters to export")
        
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        raise
    finally:
        await local_conn.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Export local posters for production')
    parser.add_argument('--dry-run', action='store_true', help='Preview what will be exported without uploading')
    args = parser.parse_args()
    
    try:
        asyncio.run(export_posters(dry_run=args.dry_run))
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
