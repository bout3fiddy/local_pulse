#!/usr/bin/env python3
"""
Replace poster image in GCS and trigger re-enrichment via Pub/Sub.

Usage:
    python scripts/replace_image_and_reenrich.py <poster_id> <local_image_path>

Example:
    python scripts/replace_image_and_reenrich.py 86fc06c2-b9cc-4052-94d3-cc0204cc7482 images/new_images/patas.pollo_post_26_08_2025_15_49_043707732213867013118.jpg
"""

import asyncio
import sys
from pathlib import Path

import asyncpg
from google.cloud import secretmanager, storage
from google.cloud.pubsub_v1 import PublisherClient

PROJECT_ID = "localpulse-469114"
GCS_BUCKET = "localpulse-posters"
ENRICHMENT_TOPIC = "poster-enrichment"


def get_database_url() -> str:
    """Get DATABASE_URL from Secret Manager."""
    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{PROJECT_ID}/secrets/DATABASE_URL/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("UTF-8")


def parse_database_url(db_url: str) -> dict:
    """Parse DATABASE_URL into connection parameters."""
    # Handle Cloud SQL Unix socket format - use Cloud SQL Proxy on localhost:5433
    if "?host=/cloudsql/" in db_url:
        parts = db_url.split("?")[0]
        parts = parts.replace("postgresql://", "").replace("postgres://", "")
        user_pass, db_part = parts.split("@/")
        user, password = user_pass.split(":")
        database = db_part

        print("⚠️  Detected Cloud SQL Unix socket format")
        print("   Using Cloud SQL Proxy on localhost:5433")
        print("   Make sure Cloud SQL Proxy is running:")
        print(f"   cloud-sql-proxy {PROJECT_ID}:europe-west1:de-onderbuik-db --port 5433")

        return {
            "user": user,
            "password": password,
            "host": "localhost",
            "port": 5433,
            "database": database,
        }
    else:
        # Standard format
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
            port = 5432

        return {
            "user": user,
            "password": password,
            "host": host,
            "port": int(port),
            "database": database,
        }


def trigger_enrichment_via_pubsub(poster_id: str) -> str:
    """Publish message to Pub/Sub to trigger enrichment pipeline."""
    publisher = PublisherClient()
    topic_path = publisher.topic_path(PROJECT_ID, ENRICHMENT_TOPIC)

    future = publisher.publish(topic_path, b"", poster_id=poster_id)
    message_id = future.result(timeout=10.0)
    return message_id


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
        print("\n📋 Step 2: Fetching poster info...")
        poster = await conn.fetchrow(
            """
            SELECT poster_id, file_path, status
            FROM posters
            WHERE poster_id = $1
        """,
            poster_id,
        )

        if not poster:
            print(f"❌ Poster {poster_id} not found!")
            return

        current_file_path = poster["file_path"]
        print(f"   Current file_path: {current_file_path}")
        print(f"   Current status: {poster['status']}")

        # Determine GCS key from current file_path or generate new one
        if current_file_path.startswith("gs://"):
            # Extract key from gs:// URI
            gcs_key = current_file_path.replace(f"gs://{GCS_BUCKET}/", "")
        else:
            # Generate new key based on filename
            filename = Path(local_image_path).name
            gcs_key = f"storage/posters/accepted/{filename}"

        print("\n📤 Step 3: Uploading new image to GCS...")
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
        print("\n💾 Step 4: Updating database file_path...")
        await conn.execute(
            """
            UPDATE posters
            SET file_path = $1,
                status = 'pending_pre_enrichment',
                compiled_pulse_script = NULL,
                compiled_at = NULL,
                enriched_at = NULL
            WHERE poster_id = $2
        """,
            gcs_uri,
            poster_id,
        )
        print("   ✅ Updated file_path and reset status")

        # Clear existing enrichment data
        print("\n🧹 Step 5: Clearing existing enrichment data...")
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        print("   ✅ Cleared vision_analysis, entities, and events")

        # Trigger enrichment via Pub/Sub
        print("\n🚀 Step 6: Triggering enrichment via Pub/Sub...")
        message_id = trigger_enrichment_via_pubsub(poster_id)
        print(f"   ✅ Published to Pub/Sub: message_id={message_id}")
        print("   Pipeline will run Stages 2-4 automatically")

        print(f"\n✅ Complete! Poster {poster_id} re-enrichment triggered.")
        print(f"   View at: https://www.localpulse.nl/#{poster_id}")
        print("\n💡 Note: Enrichment runs asynchronously. Check logs for progress:")
        print(f"   gcloud logs tail --service=enrichment-worker --region=europe-west1 --project={PROJECT_ID}")

    finally:
        await conn.close()


def main():
    if len(sys.argv) < 3:
        print("Usage: python scripts/replace_image_and_reenrich.py <poster_id> <local_image_path>")
        sys.exit(1)

    poster_id = sys.argv[1]
    local_image_path = sys.argv[2]

    asyncio.run(replace_image_and_reenrich(poster_id, local_image_path))


if __name__ == "__main__":
    main()
