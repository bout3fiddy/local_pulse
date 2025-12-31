#!/usr/bin/env python3
"""
Get detailed poster information from Supabase database.

Usage:
    poetry run python scripts/supabase/get_poster.py <poster_id>
    poetry run python scripts/supabase/get_poster.py <poster_id> --prod
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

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


def print_section(title: str, width: int = 80) -> None:
    """Print a section header."""
    print(f"\n{BOX_TL}{BOX_H * (width - 2)}{BOX_TR}")
    padding = width - len(title) - 4
    print(f"{BOX_V} {title}{' ' * padding} {BOX_V}")
    print(f"{BOX_L}{BOX_H * (width - 2)}{BOX_R}")


def print_field(label: str, value: Any, width: int = 80) -> None:
    """Print a field with label and value."""
    value_str = str(value) if value is not None else "N/A"
    if len(value_str) > width - len(label) - 6:
        value_str = value_str[: width - len(label) - 9] + "..."
    content = f" {label}: {value_str}"
    padding = width - len(content) - 2
    print(f"{BOX_V}{content}{' ' * max(0, padding)} {BOX_V}")


def print_end(width: int = 80) -> None:
    """Print section end."""
    print(f"{BOX_BL}{BOX_H * (width - 2)}{BOX_BR}")


def format_dt(dt: datetime | None) -> str:
    """Format datetime."""
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "N/A"


async def get_poster(poster_id: str, use_prod: bool) -> None:
    """
    Get detailed poster information.

    @param poster_id: UUID of the poster
    @param use_prod: Whether to use production database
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
                p.extra_context,
                p.ticketing_url,
                p.region,
                p.vision_status,
                p.vision_completed_at,
                p.compiled_at
            FROM posters p
            WHERE p.poster_id = $1
            """,
            poster_id,
        )

        if not row:
            print(f"\n❌ Poster not found: {poster_id}")
            return

        width = 80
        print_section(f"📋 POSTER DETAILS ({env_label})", width)
        print_field("Poster ID", row["poster_id"], width)
        print_field("Status", row["status"], width)
        print_field("File Path", row["file_path"], width)
        print_field("Created", format_dt(row["created_at"]), width)
        print_field("Enriched", format_dt(row["enriched_at"]), width)
        print_field("Compiled", format_dt(row["compiled_at"]), width)
        print_field("Uploaded By", row["uploaded_by"], width)
        print_field("Region", row["region"], width)
        print_field("Location Hint", row["location_hint"], width)
        print_field("Ticketing URL", row["ticketing_url"], width)
        print_field("Vision Status", row["vision_status"], width)
        print_end(width)

        if row["user_provided_urls"]:
            print_section("🔗 USER PROVIDED URLs", width)
            for url in row["user_provided_urls"]:
                print(f"{BOX_V}   • {url[:width - 8]:<{width - 6}}{BOX_V}")
            print_end(width)

        if row["extra_context"]:
            print_section("📝 EXTRA CONTEXT", width)
            ctx = row["extra_context"]
            for i in range(0, len(ctx), width - 4):
                line = ctx[i : i + width - 4]
                print(f"{BOX_V} {line:<{width - 4}} {BOX_V}")
            print_end(width)

        events = await conn.fetch(
            """
            SELECT event_id, title, location, event_datetime
            FROM events WHERE poster_id = $1
            ORDER BY event_datetime
            """,
            poster_id,
        )

        if events:
            print_section(f"🎭 EVENTS ({len(events)})", width)
            for evt in events:
                title = str(evt["title"])[:40] if evt["title"] else "Untitled"
                loc = str(evt["location"])[:20] if evt["location"] else "N/A"
                dt = format_dt(evt["event_datetime"])
                print(f"{BOX_V}   {title:<40} │ {loc:<20} │ {dt} {BOX_V}")
            print_end(width)

        entities = await conn.fetch(
            """
            SELECT entity_id, name, entity_type, confidence
            FROM entities WHERE poster_id = $1
            ORDER BY confidence DESC
            """,
            poster_id,
        )

        if entities:
            print_section(f"👥 ENTITIES ({len(entities)})", width)
            for ent in entities:
                name = str(ent["name"])[:30] if ent["name"] else "Unknown"
                etype = str(ent["entity_type"])[:15] if ent["entity_type"] else "N/A"
                conf = f"{ent['confidence']:.2f}" if ent["confidence"] else "N/A"
                print(f"{BOX_V}   {name:<30} │ {etype:<15} │ conf: {conf} {BOX_V}")
            print_end(width)

        print()

    finally:
        await conn.close()


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Get poster details from Supabase")
    parser.add_argument("poster_id", help="Poster UUID")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    args = parser.parse_args()

    asyncio.run(get_poster(args.poster_id, args.prod))


if __name__ == "__main__":
    main()
