#!/usr/bin/env python3
"""
Compare context document truncation before and after removal of aggressive limits.

This script:
1. Finds a poster with a context document
2. Shows how much would be truncated with old limits vs new limits
3. Optionally reruns enrichment to see actual impact
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Optional

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()

# Old truncation limits (before changes)
OLD_POSTER_TEXT_LIMIT = 500
OLD_CONTEXT_DOCUMENT_LIMIT = 800
OLD_SPOTIFY_LIMIT = 3000
OLD_GOOGLE_CSE_LIMIT = 8000
OLD_GOOGLE_PLACES_LIMIT = 3000

# New truncation limits (after changes)
NEW_POSTER_TEXT_LIMIT = 10_000
NEW_CONTEXT_DOCUMENT_LIMIT = 50_000
NEW_SPOTIFY_LIMIT = None  # No truncation
NEW_GOOGLE_CSE_LIMIT = None  # No truncation
NEW_GOOGLE_PLACES_LIMIT = None  # No truncation


def truncate_old(text: str, limit: int) -> tuple[str, int]:
    """Simulate old truncation behavior."""
    if not text:
        return text, 0
    if len(text) <= limit:
        return text, 0
    return text[:limit], len(text) - limit


def truncate_new(text: str, limit: Optional[int]) -> tuple[str, int]:
    """Simulate new truncation behavior."""
    if not text:
        return text, 0
    if limit is None:
        return text, 0  # No truncation
    if len(text) <= limit:
        return text, 0
    return text[:limit], len(text) - limit


async def analyze_poster(poster_id: str, *, rerun: bool = False):
    """Analyze truncation impact for a poster."""
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)

    try:
        # Get poster data
        poster_row = await conn.fetchrow(
            """
            SELECT
                p.poster_id,
                p.poster_text,
                p.status,
                va.context_document,
                va.vision_context
            FROM posters p
            LEFT JOIN vision_analysis va ON p.poster_id = va.poster_id
            WHERE p.poster_id = $1
        """,
            poster_id,
        )

        if not poster_row:
            print(f"❌ Poster not found: {poster_id}")
            return

        poster_text = poster_row.get("poster_text") or ""
        context_document = poster_row.get("context_document") or ""
        _vision_context = json.loads(poster_row.get("vision_context") or "{}")

        print("=" * 80)
        print("TRUNCATION IMPACT ANALYSIS")
        print("=" * 80)
        print(f"Poster ID: {poster_id}")
        print(f'Status: {poster_row.get("status")}')
        print()

        # Analyze poster_text
        print("📄 POSTER TEXT (OCR)")
        print("-" * 80)
        print(f"Full length: {len(poster_text):,} chars")

        old_text, old_lost = truncate_old(poster_text, OLD_POSTER_TEXT_LIMIT)
        new_text, new_lost = truncate_new(poster_text, NEW_POSTER_TEXT_LIMIT)

        print(f"  Old limit: {OLD_POSTER_TEXT_LIMIT:,} chars")
        print(f"    → Would send: {len(old_text):,} chars")
        print(
            f"    → Would lose: {old_lost:,} chars ({old_lost/len(poster_text)*100:.1f}%)"
            if poster_text
            else "    → Would lose: 0 chars"
        )

        print(f"  New limit: {NEW_POSTER_TEXT_LIMIT:,} chars")
        print(f"    → Would send: {len(new_text):,} chars")
        print(
            f"    → Would lose: {new_lost:,} chars ({new_lost/len(poster_text)*100:.1f}%)"
            if poster_text
            else "    → Would lose: 0 chars"
        )

        improvement = old_lost - new_lost
        if improvement > 0:
            print(
                f"  ✅ Improvement: {improvement:,} more chars available ({improvement/len(poster_text)*100:.1f}% of total)"
            )
        print()

        # Analyze context_document
        print("🌐 CONTEXT DOCUMENT (scraped content)")
        print("-" * 80)
        print(f"Full length: {len(context_document):,} chars")

        if context_document:
            old_doc, old_doc_lost = truncate_old(context_document, OLD_CONTEXT_DOCUMENT_LIMIT)
            new_doc, new_doc_lost = truncate_new(context_document, NEW_CONTEXT_DOCUMENT_LIMIT)

            print(f"  Old limit: {OLD_CONTEXT_DOCUMENT_LIMIT:,} chars")
            print(f"    → Would send: {len(old_doc):,} chars")
            print(
                f"    → Would lose: {old_doc_lost:,} chars ({old_doc_lost/len(context_document)*100:.1f}%)"
            )

            print(f"  New limit: {NEW_CONTEXT_DOCUMENT_LIMIT:,} chars")
            print(f"    → Would send: {len(new_doc):,} chars")
            print(
                f"    → Would lose: {new_doc_lost:,} chars ({new_doc_lost/len(context_document)*100:.1f}%)"
            )

            doc_improvement = old_doc_lost - new_doc_lost
            if doc_improvement > 0:
                print(
                    f"  ✅ Improvement: {doc_improvement:,} more chars available ({doc_improvement/len(context_document)*100:.1f}% of total)"
                )

            # Show what was being lost
            if old_doc_lost > 0:
                print()
                print("  📋 What was being lost (first 500 chars of truncated portion):")
                lost_content = context_document[
                    OLD_CONTEXT_DOCUMENT_LIMIT : OLD_CONTEXT_DOCUMENT_LIMIT + 500
                ]
                print(f'    "{lost_content}..."')
        else:
            print("  (No context document found)")
        print()

        # Get enrichment data to show JSON truncation impact
        print("🎵 ENRICHMENT DATA (JSON)")
        print("-" * 80)

        entities = await conn.fetch(
            """
            SELECT
                name, entity_type,
                spotify::text as spotify_text,
                google_places::text as google_places_text,
                social_media::text as social_media_text
            FROM entities
            WHERE poster_id = $1
            AND (spotify IS NOT NULL OR google_places IS NOT NULL OR social_media IS NOT NULL)
            LIMIT 3
        """,
            poster_id,
        )

        if entities:
            for entity in entities:
                # Build enrichment_data dict from separate columns
                enrichment_data = {}
                if entity["spotify_text"]:
                    enrichment_data["spotify"] = json.loads(entity["spotify_text"])
                if entity["google_places_text"]:
                    enrichment_data["google_places"] = json.loads(entity["google_places_text"])
                if entity["social_media_text"]:
                    enrichment_data["social_media"] = json.loads(entity["social_media_text"])

                enrichment_json = json.dumps(enrichment_data, indent=2)

                print(f'\n  Entity: {entity["name"]} ({entity["entity_type"]})')
                print(f"    Full enrichment JSON: {len(enrichment_json):,} chars")

                # Check Spotify data
                spotify = enrichment_data.get("spotify")
                if spotify:
                    spotify_json = json.dumps(spotify, indent=2)
                    old_spotify, old_spotify_lost = truncate_old(spotify_json, OLD_SPOTIFY_LIMIT)
                    new_spotify, new_spotify_lost = truncate_new(spotify_json, NEW_SPOTIFY_LIMIT)

                    print(f"    Spotify data: {len(spotify_json):,} chars")
                    print(
                        f"      Old: Would truncate to {len(old_spotify):,} chars (lose {old_spotify_lost:,})"
                    )
                    print(
                        f"      New: Would send full {len(new_spotify):,} chars (lose {new_spotify_lost:,})"
                    )
                    if old_spotify_lost > 0:
                        print(f"      ✅ Improvement: {old_spotify_lost:,} more chars")

                # Check Google CSE data
                google_cse = enrichment_data.get("google_cse")
                if google_cse:
                    cse_json = json.dumps(google_cse, indent=2)
                    old_cse, old_cse_lost = truncate_old(cse_json, OLD_GOOGLE_CSE_LIMIT)
                    new_cse, new_cse_lost = truncate_new(cse_json, NEW_GOOGLE_CSE_LIMIT)

                    print(f"    Google CSE data: {len(cse_json):,} chars")
                    print(
                        f"      Old: Would truncate to {len(old_cse):,} chars (lose {old_cse_lost:,})"
                    )
                    print(
                        f"      New: Would send full {len(new_cse):,} chars (lose {new_cse_lost:,})"
                    )
                    if old_cse_lost > 0:
                        print(f"      ✅ Improvement: {old_cse_lost:,} more chars")

                # Check Google Places data
                google_places = enrichment_data.get("google_places")
                if google_places:
                    places_json = json.dumps(google_places, indent=2)
                    old_places, old_places_lost = truncate_old(places_json, OLD_GOOGLE_PLACES_LIMIT)
                    new_places, new_places_lost = truncate_new(places_json, NEW_GOOGLE_PLACES_LIMIT)

                    print(f"    Google Places data: {len(places_json):,} chars")
                    print(
                        f"      Old: Would truncate to {len(old_places):,} chars (lose {old_places_lost:,})"
                    )
                    print(
                        f"      New: Would send full {len(new_places):,} chars (lose {new_places_lost:,})"
                    )
                    if old_places_lost > 0:
                        print(f"      ✅ Improvement: {old_places_lost:,} more chars")
        else:
            print("  (No enriched entities found)")

        print()
        print("=" * 80)
        print("SUMMARY")
        print("=" * 80)

        total_old_lost = old_lost + (old_doc_lost if context_document else 0)
        total_new_lost = new_lost + (new_doc_lost if context_document else 0)
        total_improvement = total_old_lost - total_new_lost

        print("Total data that would be lost:")
        print(f"  Old approach: {total_old_lost:,} chars")
        print(f"  New approach: {total_new_lost:,} chars")
        print(f"  ✅ Net improvement: {total_improvement:,} chars now available to LLM")

        if rerun:
            print()
            print("🔄 Rerunning enrichment with new limits...")
            print("   (This will show actual impact on consolidation)")
            # Note: User would need to run rerun_enrichment.py separately

    finally:
        await conn.close()


async def find_posters_with_context():
    """Find posters that have context documents."""
    db_url = os.getenv("DATABASE_URL_LOCAL") or os.getenv("DATABASE_URL")
    conn = await asyncpg.connect(db_url)

    try:
        rows = await conn.fetch("""
            SELECT
                p.poster_id,
                p.status,
                LENGTH(va.context_document) as context_length,
                LENGTH(p.poster_text) as poster_text_length
            FROM posters p
            JOIN vision_analysis va ON p.poster_id = va.poster_id
            WHERE va.context_document IS NOT NULL
            AND LENGTH(va.context_document) > 1000
            ORDER BY LENGTH(va.context_document) DESC
            LIMIT 10
        """)

        if rows:
            print("Posters with large context documents:")
            print("-" * 80)
            for row in rows:
                context_len = row["context_length"] or 0
                poster_len = row["poster_text_length"] or 0
                print(
                    f"  {row['poster_id']} | Status: {row['status'] or 'unknown'} | "
                    f"Context: {context_len:,} chars | "
                    f"Poster text: {poster_len:,} chars"
                )
        else:
            print("No posters with large context documents found")

    finally:
        await conn.close()


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Compare truncation impact before and after changes"
    )
    parser.add_argument("--poster-id", type=str, help="Poster ID to analyze")
    parser.add_argument(
        "--find", action="store_true", help="Find posters with large context documents"
    )
    parser.add_argument(
        "--rerun",
        action="store_true",
        help="Rerun enrichment (not implemented, use rerun_enrichment.py)",
    )

    args = parser.parse_args()

    if args.find:
        asyncio.run(find_posters_with_context())
    elif args.poster_id:
        asyncio.run(analyze_poster(args.poster_id, args.rerun))
    else:
        parser.error("Provide --poster-id or --find")


if __name__ == "__main__":
    main()
