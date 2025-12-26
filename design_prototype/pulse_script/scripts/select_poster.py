#!/usr/bin/env python3
"""
Select a poster from the database by context document length.

Purpose:
    Queries the database for top 20 posters ranked by context_document length,
    displays them to the user, and returns the selected poster's context document.
    Alternatively, if a poster_id is provided as an argument, it directly fetches
    that poster's context document without showing the selection menu.

Usage:
    python select_poster.py [poster_id]
    
    If poster_id is provided, it directly fetches that poster's context document.
    If no poster_id is provided, it shows the top 20 posters for selection.
"""

import asyncio
import os
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

import asyncpg
from dotenv import load_dotenv

load_dotenv()


def get_database_url() -> str:
    """
    Get database URL from environment variables.

    @rtype: str
    @return: Database connection string
    @raises ValueError: If no database URL found
    """
    # Check SUPABASE_DATABASE_URL first (for local testing)
    db_url = os.getenv("SUPABASE_DATABASE_URL")
    if db_url:
        return db_url
    
    # Fallback to other common names
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    if db_url:
        return db_url
    
    raise ValueError(
        "No database URL found. Set SUPABASE_DATABASE_URL, DATABASE_URL_LOCAL, or DATABASE_URL"
    )


async def get_top_posters_by_context_length(limit: int = 5) -> list[dict]:
    """
    Get top posters ranked by context_document length.

    @type limit: int
    @param limit: Number of posters to return
    @rtype: list[dict]
    @return: List of poster dictionaries with poster_id and context_length
    """
    db_url = get_database_url()
    
    # Add timeout to prevent hanging
    conn = await asyncpg.connect(
        db_url,
        statement_cache_size=0,
        command_timeout=10,  # 10 second timeout
    )
    try:
        # Simple query - just poster_id and length, no joins
        rows = await conn.fetch(
            """
            SELECT
                poster_id,
                LENGTH(context_document) as context_length
            FROM vision_analysis
            WHERE context_document IS NOT NULL
              AND LENGTH(context_document) > 0
            ORDER BY LENGTH(context_document) DESC
            LIMIT $1
        """,
            limit,
        )

        return [{"poster_id": row["poster_id"], "context_length": row["context_length"]} for row in rows]
    finally:
        await conn.close()


async def get_context_document(poster_id: str) -> str | None:
    """
    Get context document for a specific poster.

    @type poster_id: str
    @param poster_id: UUID of the poster
    @rtype: str | None
    @return: Context document text or None if not found
    """
    db_url = get_database_url()
    
    # Add timeout to prevent hanging
    conn = await asyncpg.connect(
        db_url,
        statement_cache_size=0,
        command_timeout=30,  # 30 second timeout for fetching large context doc
    )
    try:
        row = await conn.fetchrow(
            """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
        """,
            poster_id,
        )
        return row["context_document"] if row and row["context_document"] else None
    finally:
        await conn.close()


async def main():
    """Main function to list posters and get user selection, or use provided poster_id."""
    # Use stderr for all user-facing output so it's visible even when stdout is redirected
    def eprint(*args, **kwargs):
        """Print to stderr."""
        print(*args, file=sys.stderr, **kwargs)
        sys.stderr.flush()  # Force immediate flush
    
    # Check if poster_id was provided as command line argument
    poster_id_arg = sys.argv[1] if len(sys.argv) > 1 else None
    
    if poster_id_arg:
        # Direct mode: use provided poster_id
        eprint(f"📋 Using provided poster ID: {poster_id_arg}")
        eprint("📥 Fetching context document...")
        sys.stderr.flush()
        
        try:
            context_doc = await get_context_document(poster_id_arg)
            if not context_doc:
                eprint(f"❌ No context document found for poster {poster_id_arg}")
                sys.exit(1)
            
            eprint(f"✅ Found context document ({len(context_doc):,} characters)")
            sys.stderr.flush()
            
            # Output poster_id on first line, then context document (for file redirection)
            print(f"POSTER_ID:{poster_id_arg}")
            print(context_doc, end="")
            sys.stdout.flush()
            return
        except Exception as e:
            eprint(f"❌ Error fetching context document: {e}")
            sys.exit(1)
    
    # Interactive mode: show top 20 and let user select
    eprint("=" * 80)
    eprint("SELECT POSTER BY CONTEXT DOCUMENT LENGTH")
    eprint("=" * 80)
    eprint()

    # Get top 20 posters
    eprint("📋 Fetching top 20 posters by context document length...")
    sys.stderr.flush()
    try:
        eprint("   Connecting to database...")
        sys.stderr.flush()
        posters = await get_top_posters_by_context_length(limit=20)
        eprint(f"   ✅ Found {len(posters)} posters")
        sys.stderr.flush()
    except Exception as e:
        eprint(f"❌ Error querying database: {e}")
        eprint(f"   Make sure SUPABASE_DATABASE_URL is set in .env")
        sys.exit(1)

    if not posters:
        eprint("❌ No posters with context documents found")
        sys.exit(1)

    # Display posters
    eprint()
    eprint(f"Top {len(posters)} posters:")
    eprint("-" * 80)
    for i, poster in enumerate(posters, 1):
        eprint(f"{i:2d}. Poster ID: {poster['poster_id']} ({poster['context_length']:,} chars)")

    # Get user selection
    eprint("-" * 80)
    while True:
        try:
            choice = input(f"Select a poster (1-{len(posters)}): ").strip()
            choice_num = int(choice)
            if 1 <= choice_num <= len(posters):
                selected_poster = posters[choice_num - 1]
                eprint(f"\n✅ Selected: {selected_poster['poster_id']}")
                eprint(f"   Context length: {selected_poster['context_length']:,} characters")
                eprint("📥 Fetching context document...")
                sys.stderr.flush()
                break
            else:
                eprint(f"❌ Please enter a number between 1 and {len(posters)}")
        except ValueError:
            eprint("❌ Please enter a valid number")
        except KeyboardInterrupt:
            eprint("\n\n❌ Cancelled")
            sys.exit(1)

    # Get and return context document
    context_doc = await get_context_document(selected_poster["poster_id"])
    if not context_doc:
        eprint(f"❌ No context document found for poster {selected_poster['poster_id']}")
        sys.exit(1)

    # Output poster_id on first line, then context document (for file redirection)
    print(f"POSTER_ID:{selected_poster['poster_id']}")
    print(context_doc, end="")
    sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(main())

