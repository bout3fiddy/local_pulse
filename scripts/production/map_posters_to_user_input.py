#!/usr/bin/env python3
"""
Map poster filenames to user input from production Supabase database.

Purpose:
    Queries the production database to map poster filenames to user-provided
    input fields (user_provided_urls, location_hint, extra_context, ticketing_url, uploaded_by).

Usage:
    export SUPABASE_DATABASE_URL_PROD="postgresql://..."
    poetry run python scripts/production/map_posters_to_user_input.py

Output:
    Creates a JSON file mapping poster filenames to user input data.
"""

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

import asyncpg
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def extract_filename(file_path: str) -> str:
    """
    Extract filename from file path.

    Handles both GCS URIs (gs://bucket/path/to/file.jpg) and local paths.

    @param file_path: Full file path or GCS URI
    @return: Just the filename
    """
    if not file_path:
        return ""

    # Handle GCS URIs
    if file_path.startswith("gs://"):
        # Remove gs://bucket/ prefix
        path_part = file_path.split("/", 3)[-1] if "/" in file_path[5:] else file_path
        return Path(path_part).name

    # Handle local paths
    return Path(file_path).name


async def map_posters_to_user_input() -> None:
    """
    Query production database and map poster filenames to user input.

    @raises ValueError: If SUPABASE_DATABASE_URL_PROD is not set
    @raises Exception: If database connection fails
    """
    # Get production database URL
    prod_db_url = os.getenv("SUPABASE_DATABASE_URL_PROD")
    if not prod_db_url:
        raise ValueError(
            "SUPABASE_DATABASE_URL_PROD environment variable is required.\n"
            "Set it in .env file or export it before running."
        )

    print("🔌 Connecting to production Supabase database...")
    try:
        conn = await asyncpg.connect(prod_db_url)
        print("✅ Connected to production database")
    except Exception as e:
        print(f"❌ Failed to connect to database: {e}", file=sys.stderr)
        raise

    try:
        # Query all posters with user input fields
        print("📋 Querying posters from production database...")
        posters = await conn.fetch("""
            SELECT
                poster_id,
                file_path,
                user_provided_urls,
                location_hint,
                extra_context,
                ticketing_url,
                uploaded_by,
                created_at
            FROM posters
            ORDER BY created_at DESC
        """)

        if not posters:
            print("⚠️  No posters found in production database")
            return

        print(f"✅ Found {len(posters)} posters")

        # Create mapping: filename -> user input data
        mapping = {}
        stats = {
            "total_posters": len(posters),
            "with_user_provided_urls": 0,
            "with_location_hint": 0,
            "with_extra_context": 0,
            "with_ticketing_url": 0,
            "with_uploaded_by": 0,
            "with_any_user_input": 0,
        }

        for poster in posters:
            poster_id = str(poster["poster_id"])
            file_path = poster["file_path"] or ""
            filename = extract_filename(file_path)

            if not filename:
                print(f"  ⚠️  Skipping poster {poster_id}: no file_path")
                continue

            # Collect user input data
            user_input = {
                "poster_id": poster_id,
                "filename": filename,
                "file_path": file_path,
                "user_provided_urls": poster["user_provided_urls"] or [],
                "location_hint": poster["location_hint"],
                "extra_context": poster["extra_context"],
                "ticketing_url": poster["ticketing_url"],
                "uploaded_by": poster["uploaded_by"],
                "created_at": poster["created_at"].isoformat() if poster["created_at"] else None,
            }

            # Update statistics
            if user_input["user_provided_urls"]:
                stats["with_user_provided_urls"] += 1
            if user_input["location_hint"]:
                stats["with_location_hint"] += 1
            if user_input["extra_context"]:
                stats["with_extra_context"] += 1
            if user_input["ticketing_url"]:
                stats["with_ticketing_url"] += 1
            if user_input["uploaded_by"]:
                stats["with_uploaded_by"] += 1

            has_any_input = any(
                [
                    user_input["user_provided_urls"],
                    user_input["location_hint"],
                    user_input["extra_context"],
                    user_input["ticketing_url"],
                    user_input["uploaded_by"],
                ]
            )
            if has_any_input:
                stats["with_any_user_input"] += 1

            # Use filename as key (handle duplicates by appending poster_id)
            if filename in mapping:
                # If filename already exists, create a list
                if not isinstance(mapping[filename], list):
                    mapping[filename] = [mapping[filename]]
                mapping[filename].append(user_input)
            else:
                mapping[filename] = user_input

        # Output results
        output_file = Path("scripts/production/poster_user_input_mapping.json")
        output_file.parent.mkdir(parents=True, exist_ok=True)

        output_data = {
            "stats": stats,
            "mapping": mapping,
        }

        with open(output_file, "w") as f:
            json.dump(output_data, f, indent=2, ensure_ascii=False)

        print("\n" + "=" * 60)
        print("📊 Mapping Summary")
        print("=" * 60)
        print(f"  📦 Total posters: {stats['total_posters']}")
        print(f"  🔗 With user_provided_urls: {stats['with_user_provided_urls']}")
        print(f"  📍 With location_hint: {stats['with_location_hint']}")
        print(f"  📝 With extra_context: {stats['with_extra_context']}")
        print(f"  🎫 With ticketing_url: {stats['with_ticketing_url']}")
        print(f"  👤 With uploaded_by: {stats['with_uploaded_by']}")
        print(f"  ✅ With any user input: {stats['with_any_user_input']}")
        print(f"  📁 Output file: {output_file.absolute()}")
        print("=" * 60)

        # Also print a sample of mappings
        print("\n📋 Sample mappings (first 5 with user input):")
        sample_count = 0
        for filename, data in mapping.items():
            if sample_count >= 5:
                break

            # Handle both single dict and list of dicts
            items = data if isinstance(data, list) else [data]
            for item in items:
                if any(
                    [
                        item.get("user_provided_urls"),
                        item.get("location_hint"),
                        item.get("extra_context"),
                        item.get("ticketing_url"),
                        item.get("uploaded_by"),
                    ]
                ):
                    print(f"\n  📄 {filename}")
                    print(f"     Poster ID: {item['poster_id']}")
                    if item.get("user_provided_urls"):
                        print(f"     URLs: {item['user_provided_urls']}")
                    if item.get("location_hint"):
                        print(f"     Location: {item['location_hint']}")
                    if item.get("extra_context"):
                        print(f"     Context: {item['extra_context'][:100]}...")
                    if item.get("ticketing_url"):
                        print(f"     Ticketing: {item['ticketing_url']}")
                    if item.get("uploaded_by"):
                        print(f"     Uploaded by: {item['uploaded_by']}")
                    sample_count += 1
                    if sample_count >= 5:
                        break

        print("\n✅ Mapping complete!")

    finally:
        await conn.close()
        print("\n✅ Database connection closed")


if __name__ == "__main__":
    try:
        import asyncio

        asyncio.run(map_posters_to_user_input())
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        sys.exit(1)

