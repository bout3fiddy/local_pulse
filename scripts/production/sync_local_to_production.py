#!/usr/bin/env python3
"""
Sync local posters to production and trigger enrichment.

Purpose:
    1. Upload local poster images to GCS
    2. Insert poster records into production Cloud SQL
    3. Trigger enrichment via API

Usage:
    export DATABASE_URL_LOCAL="postgresql://swadhinnanda@localhost:5432/de_onderbuik_db"
    python3 scripts/sync_local_to_production.py [--dry-run]
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

import asyncpg
from google.cloud import secretmanager, storage
from google.cloud.pubsub_v1 import PublisherClient

PROJECT_ID = "localpulse-469114"
GCS_BUCKET = "localpulse-posters"
ENRICHMENT_TOPIC = "poster-enrichment"


def get_cloud_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    if "?host=/cloudsql/" in db_url:
        parts = db_url.split("?")[0]
        parts = parts.replace("postgresql://", "").replace("postgres://", "")
        user_pass, db_part = parts.split("@/")
        user, password = user_pass.split(":")
        database = db_part

        return {
            "user": user,
            "password": password,
            "host": "localhost",
            "port": 5433,
            "database": database,
        }
    else:
        parts = db_url.replace("postgresql://", "").replace("postgres://", "")
        user_pass, rest = parts.split("@")
        user, password = user_pass.split(":")

        if "/" in rest:
            host_port, database = rest.split("/")
        else:
            host_port = rest
            database = "postgres"

        if ":" in host_port:
            host, port = host_port.split(":")
        else:
            host = host_port
            port = "5432"

        return {
            "user": user,
            "password": password,
            "host": host,
            "port": int(port),
            "database": database,
        }


async def sync_posters(*, dry_run: bool = False):
    """Sync local posters to production."""
    local_db_url = os.getenv("DATABASE_URL_LOCAL")
    if not local_db_url:
        print("❌ DATABASE_URL_LOCAL environment variable required")
        print(
            "   export DATABASE_URL_LOCAL='postgresql://swadhinnanda@localhost:5432/de_onderbuik_db'"
        )
        sys.exit(1)

    print("🔐 Fetching production database credentials...")
    cloud_db_url = get_cloud_database_url()
    cloud_conn_params = parse_database_url(cloud_db_url)

    if dry_run:
        print("🔍 DRY RUN MODE - No changes will be made\n")

    # Connect to local database
    print("🔌 Connecting to local database...")
    local_conn = await asyncpg.connect(local_db_url)

    # Connect to cloud database
    print(
        f"🔌 Connecting to production database: {cloud_conn_params['database']}@{cloud_conn_params['host']}:{cloud_conn_params['port']}"
    )
    try:
        cloud_conn = await asyncpg.connect(**cloud_conn_params)
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        print("\n💡 Make sure Cloud SQL Proxy is running:")
        print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:de-onderbuik-db --port 5433")
        await local_conn.close()
        sys.exit(1)

    try:
        # Get all enriched posters from local DB
        print("\n📋 Fetching posters from local database...")
        local_posters = await local_conn.fetch("""
            SELECT
                poster_id, text_hash, file_path, processing_date, total_processing_time,
                vision_model, enrichment_providers, extracted_text, word_count,
                ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                visual_style, target_audience, atmosphere, notable_clues, poster_text,
                website_url, website_source, website_content, sscd_embedding,
                embedding_model, embedding_extracted_at, perceptual_hash, status,
                enriched_at, failed_reason, vision_status, vision_completed_at,
                atmosphere_tags, audience_tags, created_at, updated_at,
                user_provided_url, location_hint, extra_context, ticketing_url,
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
        print("\n☁️  Initializing GCS client...")
        gcs_client = storage.Client()
        bucket = gcs_client.bucket(GCS_BUCKET)

        uploaded = 0
        inserted = 0
        skipped = 0

        for poster in local_posters:
            poster_id = str(poster["poster_id"])
            local_path = poster["file_path"]

            # Skip if already in GCS
            if local_path.startswith("gs://"):
                print(f"  ⏭️  Skipping {poster_id}: already in GCS ({local_path})")
                skipped += 1
                continue

            # Handle relative paths
            if not local_path.startswith("/"):
                local_path = Path(
                    os.getenv("POSTER_STORAGE_DIR", "storage/posters")
                ) / local_path.replace("storage/posters/", "")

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

            # Check if poster already exists in production
            exists = await cloud_conn.fetchval(
                "SELECT poster_id FROM posters WHERE poster_id = $1", poster_id
            )

            if exists:
                print(f"  ⏭️  Poster {poster_id} already exists in production, skipping insert")
                skipped += 1
                continue

            # Insert into production database
            try:
                # Convert sscd_embedding array to list if needed
                sscd_embedding = poster["sscd_embedding"]
                if sscd_embedding and isinstance(sscd_embedding, (list, tuple)):
                    sscd_embedding = list(sscd_embedding)
                else:
                    sscd_embedding = None

                await cloud_conn.execute(
                    """
                    INSERT INTO posters (
                        poster_id, text_hash, file_path, processing_date, total_processing_time,
                        vision_model, enrichment_providers, extracted_text, word_count,
                        ocr_confidence, ocr_processing_time, ocr_strategy, overall_theme,
                        visual_style, target_audience, atmosphere, notable_clues, poster_text,
                        website_url, website_source, website_content, sscd_embedding,
                        embedding_model, embedding_extracted_at, perceptual_hash, status,
                        enriched_at, failed_reason, vision_status, vision_completed_at,
                        atmosphere_tags, audience_tags, created_at, updated_at,
                        user_provided_url, location_hint, extra_context, ticketing_url,
                        region, context_doc, venue_data, user_provided_urls
                    ) VALUES (
                        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18,
                        $19, $20, $21, $22, $23, $24, $25, $26, $27, $28, $29, $30, $31, $32, $33,
                        $34, $35, $36, $37, $38, $39, $40, $41, $42
                    )
                    ON CONFLICT (poster_id) DO UPDATE SET
                        file_path = EXCLUDED.file_path,
                        updated_at = NOW()
                """,
                    poster_id,
                    poster["text_hash"],
                    gcs_uri,
                    poster["processing_date"],
                    poster["total_processing_time"],
                    poster["vision_model"],
                    poster["enrichment_providers"],
                    poster["extracted_text"],
                    poster["word_count"],
                    poster["ocr_confidence"],
                    poster["ocr_processing_time"],
                    poster["ocr_strategy"],
                    poster["overall_theme"],
                    poster["visual_style"],
                    poster["target_audience"],
                    poster["atmosphere"],
                    poster["notable_clues"],
                    poster["poster_text"],
                    poster["website_url"],
                    poster["website_source"],
                    poster["website_content"],
                    sscd_embedding,
                    poster["embedding_model"],
                    poster["embedding_extracted_at"],
                    poster["perceptual_hash"],
                    "pending_pre_enrichment",  # Reset status
                    poster["enriched_at"],
                    poster["failed_reason"],
                    poster["vision_status"],
                    poster["vision_completed_at"],
                    poster["atmosphere_tags"],
                    poster["audience_tags"],
                    poster["created_at"],
                    poster["updated_at"],
                    poster["user_provided_url"],
                    poster["location_hint"],
                    poster["extra_context"],
                    poster["ticketing_url"],
                    poster["region"],
                    poster["context_doc"],
                    poster["venue_data"],
                    poster["user_provided_urls"],
                )

                inserted += 1
                print("     ✅ Inserted into production DB")

            except Exception as e:
                print(f"     ❌ Insert failed: {e}")
                skipped += 1

        print("\n📊 Summary:")
        print(f"   ✅ Uploaded to GCS: {uploaded}")
        print(f"   ✅ Inserted to DB: {inserted}")
        print(f"   ⏭️  Skipped: {skipped}")
        print(f"   📦 Total: {len(local_posters)}")

        if not dry_run and inserted > 0:
            print(f"\n🚀 Triggering enrichment for {inserted} new posters via Pub/Sub...")
            publisher = PublisherClient()
            topic_path = publisher.topic_path(PROJECT_ID, ENRICHMENT_TOPIC)

            # Publish message for each new poster
            triggered = 0
            for poster in local_posters[:inserted]:
                poster_id = str(poster["poster_id"])
                try:
                    future = publisher.publish(topic_path, b"", poster_id=poster_id)
                    future.result(timeout=5.0)
                    triggered += 1
                except Exception as e:
                    print(f"   ⚠️  Failed to trigger {poster_id}: {e}")

            print(f"   ✅ Triggered enrichment for {triggered} posters")

    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        raise
    finally:
        await local_conn.close()
        await cloud_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync local posters to production")
    parser.add_argument(
        "--dry-run", action="store_true", help="Preview what will be synced without making changes"
    )
    args = parser.parse_args()

    try:
        asyncio.run(sync_posters(dry_run=args.dry_run))
    except Exception as e:
        print(f"❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)
