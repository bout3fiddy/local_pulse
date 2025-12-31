#!/usr/bin/env python3
"""
Show compiled Pulse Script for a poster.

Usage:
    poetry run python scripts/supabase/show_pulse_script.py --latest --prod
    poetry run python scripts/supabase/show_pulse_script.py <poster_id> --prod
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()


def get_database_url(use_prod: bool) -> str:
    env_var = "SUPABASE_DATABASE_URL_PROD" if use_prod else "SUPABASE_DATABASE_URL"
    url = os.getenv(env_var)
    if not url:
        raise ValueError(f"{env_var} not set in environment.")
    return url


async def show_pulse_script(
    poster_id: str | None, use_prod: bool, use_latest: bool
) -> None:
    db_url = get_database_url(use_prod)
    env_label = "PROD" if use_prod else "STAGING"

    is_supabase = "supabase" in db_url or "pooler" in db_url
    cache_size = 0 if is_supabase else 100

    print(f"\n🔌 Connecting to {env_label} database...")
    conn = await asyncpg.connect(db_url, statement_cache_size=cache_size)

    try:
        if use_latest:
            row = await conn.fetchrow(
                """SELECT poster_id, status, compiled_pulse_script, compiled_at,
                          uploaded_by, created_at
                   FROM posters ORDER BY created_at DESC LIMIT 1"""
            )
        else:
            row = await conn.fetchrow(
                """SELECT poster_id, status, compiled_pulse_script, compiled_at,
                          uploaded_by, created_at
                   FROM posters WHERE poster_id = $1""",
                poster_id,
            )

        if not row:
            print(f"\n❌ Poster not found")
            return

        width = 100
        print(f"\n{'═' * width}")
        print(f" 📜 COMPILED PULSE SCRIPT ({env_label})")
        print(f"{'═' * width}")
        print(f" Poster ID: {row['poster_id']}")
        print(f" Status: {row['status']}")
        print(f" Created: {row['created_at']}")
        print(f" Compiled: {row['compiled_at'] or 'Not yet'}")
        print(f" Uploaded By: {row['uploaded_by']}")
        print(f"{'═' * width}")

        if row["compiled_pulse_script"]:
            script = row["compiled_pulse_script"]
            print(f"\n📏 Length: {len(script):,} characters\n")
            print(script)
            print(f"\n{'═' * width}")

            print("\n📊 SCRIPT ANALYSIS:")
            print(f"   • Entity references (@artist): {script.count('@artist')}")
            print(f"   • Venue references (@venue): {script.count('@venue')}")
            print(f"   • External links: {script.count('http')}")
            print(f"   • Entity sections (=== ENTITY:): {script.count('=== ENTITY:')}")

            sections = [
                ("Title/Header", script.startswith("#")),
                ("Genre info", "Genre:" in script or "**Genre:**" in script),
                ("Vibe/Atmosphere", "Vibe:" in script or "**Vibe:**" in script),
                ("Lineup section", "## Lineup" in script),
                ("Event Details", "## Event Details" in script),
                ("Date", "**Date:**" in script),
                ("Time", "**Time:**" in script),
                ("Venue", "**Venue:**" in script),
                ("Ticketing", "**Ticketing:**" in script or "Tickets" in script),
            ]

            print("\n   Sections:")
            for name, present in sections:
                icon = "✅" if present else "❌"
                print(f"   {icon} {name}")

        else:
            print("\n⚠️  No compiled Pulse Script yet.")
            print(f"   Status is '{row['status']}' - needs to be 'compiled'")
            print("   Run the compilation step to generate the Pulse Script.")

        print()

    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Show compiled Pulse Script")
    parser.add_argument("poster_id", nargs="?", help="Poster UUID")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument("--latest", action="store_true", help="Use latest poster")
    args = parser.parse_args()

    if not args.poster_id and not args.latest:
        parser.error("Either poster_id or --latest is required")

    asyncio.run(show_pulse_script(args.poster_id, args.prod, args.latest))


if __name__ == "__main__":
    main()
