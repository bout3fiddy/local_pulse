#!/usr/bin/env python3
"""Upload Berkeley Mono fonts to private GCS bucket.

This script uploads your licensed fonts to a private Google Cloud Storage bucket
and sets up proper access controls.

Usage:
    poetry run python scripts/upload_fonts_to_gcs.py
"""

import os
import sys
from pathlib import Path
from google.cloud import storage
from typing import List
import hashlib
import json

# Font files to protect
FONT_DIR = Path("fonts/250901L8NX359W8L/TX-02-4J26KV9W")
FONT_FILES = [
    "BerkeleyMono-Regular.woff2",
    "BerkeleyMono-Oblique.woff2", 
    "BerkeleyMono-Bold.woff2",
    "BerkeleyMono-Bold-Oblique.woff2"
]

def upload_fonts_to_gcs(bucket_name: str = "localpulse-fonts"):
    """Upload fonts to private GCS bucket.
    
    @param bucket_name: Name of GCS bucket
    @type bucket_name: str
    """
    # Initialize client
    client = storage.Client()
    
    # Try to get existing bucket first
    try:
        bucket = client.get_bucket(bucket_name)
        print(f"Using existing bucket: {bucket_name}")
    except Exception as e:
        print(f"Bucket {bucket_name} not found: {e}")
        # Try creating with project-specific name
        try:
            project_id = client.project
            bucket_name_with_project = f"{project_id}-fonts"
            bucket = client.create_bucket(
                bucket_name_with_project,
                location="europe-west4"  # Netherlands region
            )
            bucket_name = bucket_name_with_project
            print(f"Created new private bucket: {bucket_name}")
        except Exception as create_error:
            print(f"Cannot create bucket: {create_error}")
            print("Please create a bucket manually or use an existing one")
            return None
    
    # Try to set bucket to private (may not have permissions)
    try:
        bucket.iam_configuration.uniform_bucket_level_access_enabled = True
        bucket.update()
        print("Set bucket to uniform access")
    except Exception as e:
        print(f"Could not set bucket permissions (continuing anyway): {e}")
    
    # Upload each font file
    uploaded_fonts = {}
    for font_file in FONT_FILES:
        local_path = FONT_DIR / font_file
        if not local_path.exists():
            print(f"Warning: {font_file} not found, skipping...")
            continue
        
        # Calculate hash for integrity
        with open(local_path, 'rb') as f:
            content = f.read()
            file_hash = hashlib.sha256(content).hexdigest()
        
        # Upload to GCS
        blob_name = f"berkeley-mono/{font_file}"
        blob = bucket.blob(blob_name)
        blob.upload_from_filename(str(local_path))
        
        # Set metadata
        blob.metadata = {
            "license": "LT-02 Developer Font License",
            "license_number": "8N61-XYRL-6W9L-J7V4",
            "sha256": file_hash,
            "original_filename": font_file
        }
        blob.cache_control = "private, max-age=31536000"  # 1 year cache
        blob.update()
        
        uploaded_fonts[font_file] = {
            "bucket": bucket_name,
            "path": blob_name,
            "sha256": file_hash,
            "size": len(content)
        }
        
        print(f"Uploaded: {font_file} ({len(content):,} bytes)")
    
    # Save manifest
    manifest_path = Path(".font_manifest.json")
    with open(manifest_path, 'w') as f:
        json.dump(uploaded_fonts, f, indent=2)
    
    print(f"\n✅ Fonts uploaded successfully!")
    print(f"Manifest saved to: {manifest_path}")
    print("\n⚠️  Add .font_manifest.json to .gitignore!")
    
    return uploaded_fonts


if __name__ == "__main__":
    # Check for service account
    if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        print("Error: GOOGLE_APPLICATION_CREDENTIALS not set")
        print("Set it to your service account JSON file path")
        sys.exit(1)
    
    upload_fonts_to_gcs()
