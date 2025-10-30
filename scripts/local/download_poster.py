#!/usr/bin/env python3
"""
Download poster image from GCS by poster_id.

Purpose:
    Queries GCP database for poster file_path, then downloads the image
    from GCS to local storage for processing.

Usage:
    poetry run python scripts/local/download_poster.py <poster_id>
"""

import asyncio
import asyncpg
import logging
import os
import sys
from pathlib import Path
from google.cloud import storage

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def get_poster_file_path(poster_id: str, database_url: str) -> str:
    """
    Get poster file_path from GCP database.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @param database_url: GCP database URL
    @type database_url: str
    @return: GCS file path (gs://bucket/path)
    @rtype: str
    """
    # Parse Cloud SQL connection
    from apps.enrichment.config import load_config
    
    # Use enrichment config to get GCP database URL
    gcp_config = load_config()
    
    # Try Cloud SQL Proxy port first (localhost:5433)
    db_url = gcp_config.database_url
    
    # If it's a Cloud SQL URL, extract password and use localhost:5433
    if 'cloudsql' in db_url or '104.' in db_url:
        # Parse original URL to extract password and database name
        import urllib.parse
        parsed = urllib.parse.urlparse(db_url)
        password = parsed.password or ''
        user = parsed.username or 'swadhinnanda'
        database = parsed.path.lstrip('/') or 'de_onderbuik_db'
        
        # Construct new URL with localhost:5433
        if password:
            db_url = f'postgresql://{user}:{password}@localhost:5433/{database}'
        else:
            db_url = f'postgresql://{user}@localhost:5433/{database}'
        logger.info(f"   Using Cloud SQL Proxy: localhost:5433/{database}")
    
    try:
        pool = await asyncpg.create_pool(
            db_url,
            min_size=1,
            max_size=2,
            command_timeout=30  # Longer timeout for Cloud SQL Proxy
        )
        
        async with pool.acquire() as conn:
            file_path = await conn.fetchval(
                "SELECT file_path FROM posters WHERE poster_id = $1",
                poster_id
            )
        
        await pool.close()
        
        if not file_path:
            raise ValueError(f"Poster {poster_id} not found in GCP database")
        
        return file_path
        
    except Exception as e:
        logger.error(f"❌ Failed to query GCP database: {e}")
        raise


def download_from_gcs(gcs_path: str, local_dir: str) -> str:
    """
    Download poster from GCS to local directory.
    
    @param gcs_path: GCS path (gs://bucket/path/to/file.jpg)
    @type gcs_path: str
    @param local_dir: Local directory to save file
    @type local_dir: str
    @return: Local file path
    @rtype: str
    """
    # Parse GCS path
    if not gcs_path.startswith('gs://'):
        raise ValueError(f"Invalid GCS path: {gcs_path}")
    
    # Remove gs:// prefix
    path_without_prefix = gcs_path[5:]
    
    # Split bucket and blob path
    parts = path_without_prefix.split('/', 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid GCS path format: {gcs_path}")
    
    bucket_name, blob_path = parts
    
    # Create local directory
    local_path = Path(local_dir)
    local_path.mkdir(parents=True, exist_ok=True)
    
    # Download from GCS
    logger.info(f"📥 Downloading from GCS: {gcs_path}")
    
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(blob_path)
    
    # Get filename from blob path
    filename = Path(blob_path).name
    local_file_path = local_path / filename
    
    # Download blob
    blob.download_to_filename(str(local_file_path))
    
    logger.info(f"✅ Downloaded to: {local_file_path}")
    
    return str(local_file_path)


async def download_poster(poster_id: str):
    """
    Download poster from GCS by poster_id.
    
    @param poster_id: Poster UUID
    @type poster_id: str
    @return: Local file path
    @rtype: str
    """
    logger.info(f"🔍 Looking up poster_id={poster_id} in GCP database...")
    
    # Get file_path from GCP database
    file_path = await get_poster_file_path(poster_id, None)
    
    logger.info(f"   Found file_path: {file_path}")
    
    # Download from GCS
    local_dir = "storage/posters/local"
    local_file_path = download_from_gcs(file_path, local_dir)
    
    return local_file_path


async def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        logger.error("Usage: poetry run python scripts/local/download_poster.py <poster_id>")
        return 1
    
    poster_id = sys.argv[1]
    
    try:
        local_file = await download_poster(poster_id)
        logger.info("")
        logger.info(f"✅ Poster downloaded successfully!")
        logger.info(f"   Local file: {local_file}")
        logger.info(f"   Next: Run Stage 1 pipeline with this file")
        return 0
        
    except Exception as e:
        logger.error(f"❌ Failed to download poster: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

