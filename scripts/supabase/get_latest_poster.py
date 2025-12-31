#!/usr/bin/env python3
"""
Get the most recent poster from Supabase database.

Usage:
    poetry run python scripts/supabase/get_latest_poster.py           # Staging
    poetry run python scripts/supabase/get_latest_poster.py --prod    # Production
    poetry run python scripts/supabase/get_latest_poster.py --prod --full  # With context
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()

BOX_TL, BOX_TR, BOX_BL, BOX_BR = "┌", "┐", "└", "┘"
BOX_H, BOX_V, BOX_L, BOX_R = "─", "│", "├", "┤"


def get_database_url(use_prod: bool) -> str:
    """Get database URL based on environment."""
    env_var = "SUPABASE_DATABASE_URL_PROD" if use_prod else "SUPABASE_DATABASE_URL"
    url = os.getenv(env_var)
    if not url:
        raise ValueError(f"{env_var} not set in environment.")
    return url


def print_box(title: str, content: dict[str, str], width: int = 80) -> None:
    """Print a TUI box with key-value pairs."""
    print(f"\n{BOX_TL}{BOX_H * (width - 2)}{BOX_TR}")
    padding = width - len(title) - 4
    print(f"{BOX_V} {title}{' ' * padding} {BOX_V}")
    print(f"{BOX_L}{BOX_H * (width - 2)}{BOX_R}")

    for key, value in content.items():
        value_str = str(value) if value else "N/A"
        if len(value_str) > width - len(key) - 8:
            value_str = value_str[: width - len(key) - 11] + "..."
        line = f" {key}: {value_str}"
        padding = width - len(line) - 2
        print(f"{BOX_V}{line}{' ' * max(0, padding)} {BOX_V}")

    print(f"{BOX_BL}{BOX_H * (width - 2)}{BOX_BR}")


def format_dt(dt: datetime | None) -> str:
    """Format datetime."""
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "N/A"


async def get_latest_poster(use_prod: bool, show_full: bool) -> None:
    """
    Get the most recent poster.

    @param use_prod: Whether to use production database
    @param show_full: Whether to show full details including context
    """
    db_url = get_database_url(use_prod)
    env_label = "PROD" if use_prod else "STAGING"

    is_supabase = "supabase" in db_url or "pooler" in db_url
    cache_size = 0 if is_supabase else 100

    print(f"\n🔌 Connecting to {env_label} database...")
    conn = await asyncpg.connect(db_url, statement_cache_size=cache_size)

    try:
        row = await conn.fetchrow(
            """
            SELECT
                p.poster_id,
                p.status,
                p.file_path,
                p.created_at,
                p.enriched_at,
                p.uploaded_by,
                p.user_provided_urls,
                p.location_hint,
                p.region,
                va.context_document,
                va.poster_text,
                e.title as event_title,
                e.location as event_location,
                e.event_datetime
            FROM posters p
            LEFT JOIN vision_analysis va ON p.poster_id = va.poster_id
            LEFT JOIN events e ON p.poster_id = e.poster_id
            ORDER BY p.created_at DESC
            LIMIT 1
            """
        )

        if not row:
            print(f"\n❌ No posters found in {env_label} database")
            return

        width = 90
        content = {
            "Poster ID": str(row["poster_id"]),
            "Status": row["status"],
            "Created": format_dt(row["created_at"]),
            "Enriched": format_dt(row["enriched_at"]),
            "Uploaded By": row["uploaded_by"],
            "Region": row["region"],
            "Location Hint": row["location_hint"],
            "Event Title": row["event_title"],
            "Event Location": row["event_location"],
            "Event DateTime": format_dt(row["event_datetime"]),
            "File Path": row["file_path"],
        }

        print_box(f"🆕 LATEST POSTER ({env_label})", content, width)

        if row["user_provided_urls"]:
            print(f"\n{BOX_TL}{BOX_H * (width - 2)}{BOX_TR}")
            print(f"{BOX_V} 🔗 User Provided URLs{' ' * (width - 25)}{BOX_V}")
            print(f"{BOX_L}{BOX_H * (width - 2)}{BOX_R}")
            for url in row["user_provided_urls"]:
                truncated = url[: width - 6] if len(url) > width - 6 else url
                padding = width - len(truncated) - 5
                print(f"{BOX_V}   {truncated}{' ' * padding}{BOX_V}")
            print(f"{BOX_BL}{BOX_H * (width - 2)}{BOX_BR}")

        if show_full:
            if row["context_document"]:
                print(f"\n{'=' * width}")
                print(" CONTEXT DOCUMENT")
                print(f"{'=' * width}")
                print(f"\n📏 Length: {len(row['context_document']):,} chars\n")
                print(row["context_document"])

            if row["poster_text"]:
                print(f"\n{'─' * width}")
                print(" POSTER TEXT (OCR)")
                print(f"{'─' * width}")
                print(row["poster_text"][:1500])
                if len(row["poster_text"]) > 1500:
                    print(f"\n... (truncated, {len(row['poster_text']):,} total)")

        entity_count = await conn.fetchval(
            "SELECT COUNT(*) FROM entities WHERE poster_id = $1",
            row["poster_id"],
        )
        event_count = await conn.fetchval(
            "SELECT COUNT(*) FROM events WHERE poster_id = $1",
            row["poster_id"],
        )

        print(f"\n📊 Related: {entity_count} entities, {event_count} events")
        print(f"💡 Run with --full to see context document\n")

    finally:
        await conn.close()


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Get the latest poster from Supabase")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument(
        "--full", action="store_true", help="Show full details with context document"
    )
    args = parser.parse_args()

    asyncio.run(get_latest_poster(args.prod, args.full))


if __name__ == "__main__":
    main()
