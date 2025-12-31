#!/usr/bin/env python3
"""
List all posters from Supabase database with TUI-style output.

Usage:
    poetry run python scripts/supabase/list_posters.py           # Staging DB
    poetry run python scripts/supabase/list_posters.py --prod    # Production DB
    poetry run python scripts/supabase/list_posters.py --limit 5 # Limit results
"""

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()

# TUI box characters
BOX_TL = "┌"
BOX_TR = "┐"
BOX_BL = "└"
BOX_BR = "┘"
BOX_H = "─"
BOX_V = "│"
BOX_T = "┬"
BOX_B = "┴"
BOX_L = "├"
BOX_R = "┤"
BOX_X = "┼"

DEFAULT_LIMIT = 20


def get_database_url(use_prod: bool) -> str:
    """
    Get database URL based on environment.

    @param use_prod: Whether to use production database
    @return: Database connection URL
    @raises ValueError: If required environment variable is not set
    """
    if use_prod:
        url = os.getenv("SUPABASE_DATABASE_URL_PROD")
        if not url:
            raise ValueError(
                "SUPABASE_DATABASE_URL_PROD not set. "
                "Add it to your .env file for production access."
            )
        return url

    url = os.getenv("SUPABASE_DATABASE_URL")
    if not url:
        raise ValueError(
            "SUPABASE_DATABASE_URL not set. "
            "Add it to your .env file for staging access."
        )
    return url


def print_box_line(width: int, left: str, fill: str, right: str) -> None:
    """Print a horizontal box line."""
    print(f"{left}{fill * width}{right}")


def truncate(text: str | None, max_len: int) -> str:
    """Truncate text with ellipsis if too long."""
    if text is None:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def format_datetime(dt: datetime | None) -> str:
    """Format datetime for display."""
    if dt is None:
        return "N/A"
    return dt.strftime("%Y-%m-%d %H:%M")


async def list_posters(use_prod: bool, limit: int) -> None:
    """
    List posters from database with TUI output.

    @param use_prod: Whether to use production database
    @param limit: Maximum number of posters to display
    """
    db_url = get_database_url(use_prod)
    env_label = "PROD" if use_prod else "STAGING"

    # Detect pgbouncer (Supabase uses it) - disable statement cache
    is_supabase = "supabase" in db_url or "pooler" in db_url
    cache_size = 0 if is_supabase else 100

    print(f"\n🔌 Connecting to {env_label} database...")
    conn = await asyncpg.connect(db_url, statement_cache_size=cache_size)

    try:
        # Get total count
        total_count = await conn.fetchval("SELECT COUNT(*) FROM posters")

        # Get posters
        rows = await conn.fetch(
            """
            SELECT
                poster_id,
                status,
                created_at,
                enriched_at,
                uploaded_by,
                location_hint
            FROM posters
            ORDER BY created_at DESC
            LIMIT $1
            """,
            limit,
        )

        # Print header
        width = 100
        print()
        print_box_line(width, BOX_TL, BOX_H, BOX_TR)
        title = f" 📋 POSTERS ({env_label}) - Total: {total_count}, Showing: {len(rows)} "
        padding = width - len(title)
        print(f"{BOX_V}{title}{' ' * padding}{BOX_V}")
        print_box_line(width, BOX_L, BOX_H, BOX_R)

        # Column headers
        header = f" {'ID':<36} │ {'Status':<12} │ {'Created':<16} │ {'Uploaded By':<20} "
        print(f"{BOX_V}{header:<{width}}{BOX_V}")
        print_box_line(width, BOX_L, BOX_H, BOX_R)

        # Print rows
        for row in rows:
            poster_id = str(row["poster_id"])[:36]
            status = truncate(row["status"], 12)
            created = format_datetime(row["created_at"])
            uploaded_by = truncate(row["uploaded_by"], 20)

            line = f" {poster_id:<36} │ {status:<12} │ {created:<16} │ {uploaded_by:<20} "
            print(f"{BOX_V}{line:<{width}}{BOX_V}")

        print_box_line(width, BOX_BL, BOX_H, BOX_BR)

        # Summary stats
        print(f"\n📊 Summary:")
        status_counts = await conn.fetch(
            "SELECT status, COUNT(*) as count FROM posters GROUP BY status ORDER BY count DESC"
        )
        for row in status_counts:
            print(f"   • {row['status'] or 'NULL'}: {row['count']}")

        print()

    finally:
        await conn.close()


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description="List posters from Supabase database"
    )
    parser.add_argument(
        "--prod",
        action="store_true",
        help="Use production database (SUPABASE_DATABASE_URL_PROD)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Maximum number of posters to display (default: {DEFAULT_LIMIT})",
    )
    args = parser.parse_args()

    asyncio.run(list_posters(args.prod, args.limit))


if __name__ == "__main__":
    main()
