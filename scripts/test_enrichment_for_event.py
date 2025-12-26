#!/usr/bin/env python3
"""
Test enrichment for a specific event from Cloud SQL.

Fetches event data (poster image, user inputs, location hint) and runs enrichment locally.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

# Add project root to path FIRST
# When script is run, __file__ is the script path
# We need to go up 2 levels: scripts/test_enrichment_for_event.py -> scripts -> project_root
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent.parent
# Add both project root and current directory
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
if "." not in sys.path:
    sys.path.insert(0, ".")

# Set LOCAL_MODE before importing
os.environ["LOCAL_MODE"] = "true"

# Import after path is set
from dotenv import load_dotenv

load_dotenv()

import asyncpg

try:
    from google.cloud import storage
except ImportError:
    storage = None

from apps.enrichment.config import load_config
from apps.shared.path_utils import validate_path_component
from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor
from apps.enrichment.pre_enrichment import PreEnrichmentProcessor
from apps.ingestion.core.database import get_database_pool

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


async def get_database_url():
    """Get database URL from environment or Secret Manager."""
    # Try Cloud SQL Proxy first if flag is set
    if os.getenv("USE_CLOUD_SQL_PROXY", "").lower() == "true":
        try:
            from apps.frontend.config import get_settings

            settings = get_settings()
            return settings.database_url
        except Exception as e:
            logger.warning(f"Failed to get Cloud SQL URL: {e}")

    # Try local database
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    if db_url:
        return db_url

    raise ValueError("No database URL found. Set DATABASE_URL or USE_CLOUD_SQL_PROXY=true")


async def find_event_by_title(title_pattern: str) -> Optional[dict]:
    """Find event by title pattern."""
    db_url = await get_database_url()
    conn = await asyncpg.connect(db_url)

    try:
        query = """
            SELECT
                p.poster_id,
                p.file_path,
                p.user_provided_urls,
                p.location_hint,
                p.extra_context,
                p.ticketing_url,
                e.title,
                e.location,
                e.event_datetime
            FROM posters p
            LEFT JOIN events e ON p.poster_id = e.poster_id
            WHERE LOWER(e.title) LIKE LOWER($1)
            ORDER BY p.enriched_at DESC
            LIMIT 1
        """

        row = await conn.fetchrow(query, f"%{title_pattern}%")

        if row:
            return {
                "poster_id": str(row["poster_id"]),
                "file_path": row["file_path"],
                "user_provided_urls": row["user_provided_urls"],
                "location_hint": row["location_hint"],
                "extra_context": row["extra_context"],
                "ticketing_url": row["ticketing_url"],
                "title": row["title"],
                "location": row["location"],
                "event_datetime": row["event_datetime"],
            }

        return None
    finally:
        await conn.close()


def download_image_from_gcs(file_path: str, local_path: Path) -> bool:
    """Download image from GCS bucket."""
    if storage is None:
        logger.error(
            "❌ google-cloud-storage not installed. Install with: pip install google-cloud-storage"
        )
        return False

    # SECURITY: Validate file_path from database to prevent path traversal
    if not validate_path_component(file_path):
        logger.error(f"❌ Invalid file_path from database (potential path traversal): {file_path}")
        return False

    try:
        bucket_name = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(file_path)

        logger.info(f"📥 Downloading {file_path} from GCS...")
        blob.download_to_filename(str(local_path))
        logger.info(f"✅ Downloaded to {local_path}")
        return True
    except Exception as e:
        logger.error(f"❌ Failed to download image: {e}")
        return False


async def clear_enrichment_data(poster_id: str, db_pool):
    """Clear existing enrichment data for poster."""
    async with db_pool.acquire() as conn:
        await conn.execute("DELETE FROM entities WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM vision_analysis WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM poster_costs WHERE poster_id = $1", poster_id)
        await conn.execute("DELETE FROM api_call_metrics WHERE poster_id = $1", poster_id)
        await conn.execute(
            "UPDATE posters SET status = 'pending_enrichment' WHERE poster_id = $1", poster_id
        )
        logger.info(f"🧹 Cleared enrichment data for {poster_id}")


async def run_enrichment(
    poster_id: str,
    image_path: Path,
    user_provided_urls: Optional[list],
    location_hint: Optional[str],
    extra_context: Optional[str],
    ticketing_url: Optional[str],
):
    """Run enrichment for poster."""
    logger.info("=" * 60)
    logger.info("RUNNING ENRICHMENT")
    logger.info("=" * 60)

    # Initialize database pool
    db_pool = await get_database_pool()

    # Clear existing enrichment data
    await clear_enrichment_data(poster_id, db_pool)

    # Load config
    config = load_config()

    # Stage 2: Pre-enrichment
    logger.info("\n" + "=" * 60)
    logger.info("STAGE 2: PRE-ENRICHMENT")
    logger.info("=" * 60)

    pre_processor = PreEnrichmentProcessor(db_pool=db_pool, config=config)

    metadata = {
        "user_provided_urls": user_provided_urls,
        "location_hint": location_hint,
        "extra_context": extra_context,
        "ticketing_url": ticketing_url,
    }

    # Pre-enrichment doesn't need image_path or metadata - it loads from DB
    result = await pre_processor.process(poster_id=poster_id, force=True)

    if not result.success:
        logger.error(f"❌ Pre-enrichment failed: {result.error}")
        return

    logger.info("✅ Pre-enrichment complete")

    # Stage 3: Deep enrichment
    logger.info("\n" + "=" * 60)
    logger.info("STAGE 3: DEEP ENRICHMENT")
    logger.info("=" * 60)

    deep_processor = DeepEnrichmentProcessor(db_pool=db_pool, config=config)

    await deep_processor.process(poster_id=poster_id, force=True)

    logger.info("✅ Deep enrichment complete")

    # Check results
    async with db_pool.acquire() as conn:
        entities = await conn.fetch(
            """
            SELECT name, entity_type, confidence, spotify::text as spotify_data
            FROM entities
            WHERE poster_id = $1
            ORDER BY confidence DESC
        """,
            poster_id,
        )

        logger.info("\n" + "=" * 60)
        logger.info("ENRICHMENT RESULTS")
        logger.info("=" * 60)

        for entity in entities:
            spotify_data = json.loads(entity["spotify_data"]) if entity["spotify_data"] else None
            logger.info(
                f"\n{entity['name']} ({entity['entity_type']}) - confidence: {entity['confidence']:.2f}"
            )
            if spotify_data:
                followers = spotify_data.get("followers", 0)
                popularity = spotify_data.get("popularity", 0)
                tracks = len(spotify_data.get("top_tracks", []))
                albums = len(spotify_data.get("albums", []))
                logger.info(
                    f"  Spotify: {followers} followers, {popularity} popularity, {tracks} tracks, {albums} albums"
                )
                if not (tracks > 0 or albums > 0 or (followers >= 10 and popularity >= 5)):
                    logger.warning("  ⚠️  EMPTY SPOTIFY PROFILE (should be rejected)")
            else:
                logger.info("  No Spotify data")


async def main():
    parser = argparse.ArgumentParser(description="Test enrichment for a specific event")
    parser.add_argument("--title", type=str, help="Event title pattern to search")
    parser.add_argument("--poster-id", type=str, help="Poster ID (UUID)")

    args = parser.parse_args()

    if not args.title and not args.poster_id:
        parser.error("Must provide either --title or --poster-id")

    # Find event
    if args.poster_id:
        db_url = await get_database_url()
        conn = await asyncpg.connect(db_url)
        try:
            row = await conn.fetchrow(
                """
                SELECT
                    p.poster_id, p.file_path, p.user_provided_urls,
                    p.location_hint, p.extra_context, p.ticketing_url,
                    e.title, e.location, e.event_datetime
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                WHERE p.poster_id = $1
            """,
                args.poster_id,
            )

            if not row:
                logger.error(f"❌ Poster not found: {args.poster_id}")
                return 1

            event_data = {
                "poster_id": str(row["poster_id"]),
                "file_path": row["file_path"],
                "user_provided_urls": row["user_provided_urls"],
                "location_hint": row["location_hint"],
                "extra_context": row["extra_context"],
                "ticketing_url": row["ticketing_url"],
                "title": row["title"],
                "location": row["location"],
                "event_datetime": row["event_datetime"],
            }
        finally:
            await conn.close()
    else:
        event_data = await find_event_by_title(args.title)
        if not event_data:
            logger.error(f"❌ Event not found: {args.title}")
            return 1

    logger.info("=" * 60)
    logger.info("EVENT DATA")
    logger.info("=" * 60)
    logger.info(f"Poster ID: {event_data['poster_id']}")
    logger.info(f"Title: {event_data['title']}")
    logger.info(f"Location: {event_data['location']}")
    logger.info(f"File Path: {event_data['file_path']}")
    logger.info(f"User URLs: {event_data['user_provided_urls']}")
    logger.info(f"Location Hint: {event_data['location_hint']}")
    logger.info(f"Extra Context: {event_data['extra_context']}")
    logger.info(f"Ticketing URL: {event_data['ticketing_url']}")

    # Handle image path (local or GCS)
    file_path = event_data["file_path"]
    if file_path.startswith("gs://"):
        # GCS path - download it
        with tempfile.TemporaryDirectory() as tmpdir:
            local_image_path = Path(tmpdir) / Path(file_path).name

            if not download_image_from_gcs(file_path, local_image_path):
                logger.error("❌ Failed to download image")
                return 1

            # Run enrichment (image_path not actually used - processor loads from DB)
            await run_enrichment(
                poster_id=event_data["poster_id"],
                image_path=local_image_path,
                user_provided_urls=event_data["user_provided_urls"],
                location_hint=event_data["location_hint"],
                extra_context=event_data["extra_context"],
                ticketing_url=event_data["ticketing_url"],
            )
    else:
        # Local path - check if file exists
        local_image_path = Path(file_path)
        if not local_image_path.exists():
            # Try relative to project root
            project_root = Path(__file__).parent.parent
            local_image_path = project_root / file_path
            if not local_image_path.exists():
                logger.warning(
                    f"⚠️  Image file not found at {file_path}, but continuing (processor loads from DB)"
                )
                local_image_path = None

        # Run enrichment (image_path not actually used - processor loads from DB)
        await run_enrichment(
            poster_id=event_data["poster_id"],
            image_path=local_image_path if local_image_path else Path(file_path),
            user_provided_urls=event_data["user_provided_urls"],
            location_hint=event_data["location_hint"],
            extra_context=event_data["extra_context"],
            ticketing_url=event_data["ticketing_url"],
        )

    logger.info("\n✅ Enrichment test complete!")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
