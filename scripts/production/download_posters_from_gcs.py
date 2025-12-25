#!/usr/bin/env python3
"""
Download all posters from production GCS bucket.

Purpose:
    Downloads all poster images from the production Google Cloud Storage bucket
    to local storage, preserving directory structure.

Usage:
    export GOOGLE_APPLICATION_CREDENTIALS="secrets/localpulse-469114-506965ea42a6.json"
    poetry run python scripts/production/download_posters_from_gcs.py

Environment Variables:
    GOOGLE_APPLICATION_CREDENTIALS: Path to GCP service account key file
    GCS_BUCKET_NAME: GCS bucket name (default: localpulse-posters)
    POSTER_STORAGE_DIR: Local directory to save posters (default: storage/posters)
"""

import os
import sys
from pathlib import Path

from google.cloud import storage

from apps.shared.path_utils import safe_path

GCS_BUCKET = os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
LOCAL_STORAGE_DIR = os.getenv("POSTER_STORAGE_DIR", "storage/posters")


def download_all_posters() -> None:
    """
    Download all posters from GCS bucket to local storage.

    Downloads all blobs from the production GCS bucket and saves them
    to the local storage directory, preserving the directory structure.

    @raises Exception: If GCS client initialization fails
    @raises Exception: If bucket access fails
    """
    print(f"☁️  Connecting to GCS bucket: {GCS_BUCKET}")

    # Initialize GCS client
    try:
        client = storage.Client()
        bucket = client.bucket(GCS_BUCKET)
        print(f"✅ Connected to bucket: {GCS_BUCKET}")
    except Exception as e:
        print(f"❌ Failed to initialize GCS client: {e}", file=sys.stderr)
        print("\n💡 Make sure GOOGLE_APPLICATION_CREDENTIALS is set:", file=sys.stderr)
        print("   export GOOGLE_APPLICATION_CREDENTIALS=\"secrets/localpulse-469114-506965ea42a6.json\"", file=sys.stderr)
        raise

    # List all blobs in the bucket
    print("📋 Listing all blobs in bucket...")
    try:
        blobs = list(bucket.list_blobs())
        print(f"✅ Found {len(blobs)} blobs in bucket")
    except Exception as e:
        print(f"❌ Failed to list blobs: {e}", file=sys.stderr)
        raise

    if not blobs:
        print("⚠️  No blobs found in bucket")
        return

    # Create local storage directory
    local_base = Path(LOCAL_STORAGE_DIR)
    local_base.mkdir(parents=True, exist_ok=True)
    print(f"📁 Local storage directory: {local_base.absolute()}")

    downloaded = 0
    skipped = 0
    errors = 0
    total_size = 0

    # Download each blob
    for i, blob in enumerate(blobs, 1):
        blob_name = blob.name
        print(f"\n[{i}/{len(blobs)}] 📥 {blob_name}")

        # Determine local file path (preserve directory structure)
        # Remove bucket prefix if present
        if blob_name.startswith(f"{GCS_BUCKET}/"):
            blob_name = blob_name[len(f"{GCS_BUCKET}/"):]

        # SECURITY: Validate path to prevent path traversal attacks (CWE-22)
        try:
            local_path = safe_path(local_base, blob_name)
        except ValueError as e:
            print(f"  ⚠️  Skipping unsafe blob name: {blob_name} ({e})")
            errors += 1
            continue

        local_path.parent.mkdir(parents=True, exist_ok=True)

        # Skip if file already exists
        if local_path.exists():
            file_size = local_path.stat().st_size
            if file_size == blob.size:
                print(f"  ⏭️  Already exists ({file_size:,} bytes) - skipping")
                skipped += 1
                total_size += file_size
                continue
            else:
                print(f"  ⚠️  File exists but size differs ({file_size:,} vs {blob.size:,} bytes) - re-downloading")

        try:
            # Download blob
            blob.download_to_filename(str(local_path))
            file_size = local_path.stat().st_size
            print(f"  ✅ Downloaded ({file_size:,} bytes)")
            downloaded += 1
            total_size += file_size
        except Exception as e:
            print(f"  ❌ Download failed: {e}")
            errors += 1
            # Remove partial file if it exists
            if local_path.exists():
                local_path.unlink()

    # Print summary
    print("\n" + "=" * 60)
    print("📊 Download Summary")
    print("=" * 60)
    print(f"  ✅ Downloaded: {downloaded}")
    print(f"  ⏭️  Skipped (already exists): {skipped}")
    print(f"  ❌ Errors: {errors}")
    print(f"  📦 Total blobs: {len(blobs)}")
    print(f"  💾 Total size: {total_size:,} bytes ({total_size / 1024 / 1024:.2f} MB)")
    print(f"  📁 Local directory: {local_base.absolute()}")
    print("=" * 60)

    if errors > 0:
        print(f"\n⚠️  {errors} files failed to download. Check errors above.")
        sys.exit(1)
    else:
        print("\n✅ All posters downloaded successfully!")


if __name__ == "__main__":
    try:
        download_all_posters()
    except KeyboardInterrupt:
        print("\n\n⚠️  Download interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}", file=sys.stderr)
        sys.exit(1)

