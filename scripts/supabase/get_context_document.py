#!/usr/bin/env python3
"""
Fetch context document for a poster from Supabase database.

Usage:
    poetry run python scripts/supabase/get_context_document.py <poster_id>
    poetry run python scripts/supabase/get_context_document.py <poster_id> --prod
    poetry run python scripts/supabase/get_context_document.py --latest --prod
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


def print_header(title: str, width: int = 100) -> None:
    """Print TUI header."""
    print(f"\n{BOX_TL}{BOX_H * (width - 2)}{BOX_TR}")
    padding = width - len(title) - 4
    print(f"{BOX_V} {title}{' ' * padding} {BOX_V}")
    print(f"{BOX_L}{BOX_H * (width - 2)}{BOX_R}")


def print_footer(width: int = 100) -> None:
    """Print TUI footer."""
    print(f"{BOX_BL}{BOX_H * (width - 2)}{BOX_BR}")


def format_dt(dt: datetime | None) -> str:
    """Format datetime."""
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "N/A"


async def get_context_document(
    poster_id: str | None, use_prod: bool, use_latest: bool
) -> None:
    """
    Fetch and display context document.

    @param poster_id: UUID of the poster (optional if use_latest)
    @param use_prod: Whether to use production database
    @param use_latest: Fetch the most recent poster's context document
    """
    db_url = get_database_url(use_prod)
    env_label = "PROD" if use_prod else "STAGING"

    is_supabase = "supabase" in db_url or "pooler" in db_url
    cache_size = 0 if is_supabase else 100

    print(f"\n🔌 Connecting to {env_label} database...")
    conn = await asyncpg.connect(db_url, statement_cache_size=cache_size)

    try:
        if use_latest:
            row = await conn.fetchrow(
                """
                SELECT
                    va.poster_id,
                    va.created_at,
                    va.context_document,
                    va.poster_text,
                    p.status,
                    p.uploaded_by,
                    p.location_hint,
                    e.title as event_title
                FROM vision_analysis va
                JOIN posters p ON va.poster_id = p.poster_id
                LEFT JOIN events e ON p.poster_id = e.poster_id
                ORDER BY p.created_at DESC
                LIMIT 1
                """
            )
        else:
            if not poster_id:
                print("❌ Either --latest or a poster_id is required")
                return

            row = await conn.fetchrow(
                """
                SELECT
                    va.poster_id,
                    va.created_at,
                    va.context_document,
                    va.poster_text,
                    p.status,
                    p.uploaded_by,
                    p.location_hint,
                    e.title as event_title
                FROM vision_analysis va
                JOIN posters p ON va.poster_id = p.poster_id
                LEFT JOIN events e ON p.poster_id = e.poster_id
                WHERE va.poster_id = $1
                LIMIT 1
                """,
                poster_id,
            )

        if not row:
            if use_latest:
                poster_count = await conn.fetchval("SELECT COUNT(*) FROM posters")
                if poster_count > 0:
                    latest = await conn.fetchrow(
                        "SELECT poster_id, status FROM posters ORDER BY created_at DESC LIMIT 1"
                    )
                    print(f"\n⚠️  Latest poster ({latest['poster_id']}) has no context document yet.")
                    print(f"   Status: {latest['status']}")
                    print("   Context documents are created during enrichment.")
                else:
                    print("\n❌ No posters found in database")
            else:
                print(f"\n❌ No context document found for poster: {poster_id}")
            return

        width = 100
        print_header(f"📄 CONTEXT DOCUMENT ({env_label})", width)

        info_lines = [
            f"Poster ID: {row['poster_id']}",
            f"Status: {row['status']}",
            f"Created: {format_dt(row['created_at'])}",
            f"Event: {row['event_title'] or 'N/A'}",
            f"Uploaded By: {row['uploaded_by'] or 'N/A'}",
        ]

        for line in info_lines:
            padding = width - len(line) - 4
            print(f"{BOX_V} {line}{' ' * padding} {BOX_V}")

        print_footer(width)

        context_doc = row["context_document"]
        if context_doc:
            print(f"\n{'=' * width}")
            print(" CONTEXT DOCUMENT CONTENT")
            print(f"{'=' * width}")
            print(f"\n📏 Length: {len(context_doc):,} characters\n")
            print(context_doc)
            print(f"\n{'=' * width}")
        else:
            print("\n⚠️  No context document content available")

        poster_text = row["poster_text"]
        if poster_text:
            print(f"\n{'─' * width}")
            print(" POSTER TEXT (OCR)")
            print(f"{'─' * width}")
            print(poster_text[:2000])
            if len(poster_text) > 2000:
                print(f"\n... (truncated, total {len(poster_text):,} chars)")

        print()

    finally:
        await conn.close()


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(
        description="Fetch context document for a poster"
    )
    parser.add_argument("poster_id", nargs="?", help="Poster UUID")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument(
        "--latest", action="store_true", help="Get the most recent poster"
    )
    args = parser.parse_args()

    if not args.poster_id and not args.latest:
        parser.error("Either poster_id or --latest is required")

    asyncio.run(get_context_document(args.poster_id, args.prod, args.latest))


if __name__ == "__main__":
    main()
