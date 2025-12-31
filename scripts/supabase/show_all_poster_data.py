#!/usr/bin/env python3
"""
Show ALL database fields for a poster with TUI output.

Usage:
    poetry run python scripts/supabase/show_all_poster_data.py --latest --prod
    poetry run python scripts/supabase/show_all_poster_data.py <poster_id> --prod
"""

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncpg
from dotenv import load_dotenv

load_dotenv()

BOX_TL, BOX_TR, BOX_BL, BOX_BR = "┌", "┐", "└", "┘"
BOX_H, BOX_V, BOX_L, BOX_R = "─", "│", "├", "┤"
BOX_DB_H = "═"


def get_database_url(use_prod: bool) -> str:
    env_var = "SUPABASE_DATABASE_URL_PROD" if use_prod else "SUPABASE_DATABASE_URL"
    url = os.getenv(env_var)
    if not url:
        raise ValueError(f"{env_var} not set in environment.")
    return url


def section_header(title: str, width: int = 100, char: str = "═") -> None:
    print(f"\n{char * width}")
    print(f" {title}")
    print(f"{char * width}")


def format_value(value: Any, max_len: int = 80) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, timedelta):
        return str(value)
    if isinstance(value, (list, dict)):
        s = json.dumps(value, indent=2, default=str)
        if len(s) > max_len:
            return s[:max_len] + "..."
        return s
    s = str(value)
    if len(s) > max_len:
        return s[:max_len] + "..."
    return s


def print_field(label: str, value: Any, indent: int = 2) -> None:
    formatted = format_value(value)
    prefix = " " * indent
    if "\n" in formatted:
        print(f"{prefix}{label}:")
        for line in formatted.split("\n"):
            print(f"{prefix}  {line}")
    else:
        print(f"{prefix}{label}: {formatted}")


def print_box(title: str, fields: dict[str, Any], width: int = 100) -> None:
    print(f"\n{BOX_TL}{BOX_H * (width - 2)}{BOX_TR}")
    print(f"{BOX_V} {title:<{width - 4}} {BOX_V}")
    print(f"{BOX_L}{BOX_H * (width - 2)}{BOX_R}")

    for label, value in fields.items():
        formatted = format_value(value, width - len(label) - 8)
        if "\n" not in formatted:
            line = f" {label}: {formatted}"
            padding = width - len(line) - 2
            print(f"{BOX_V}{line}{' ' * max(0, padding)} {BOX_V}")
        else:
            print(f"{BOX_V} {label}:{' ' * (width - len(label) - 5)}{BOX_V}")
            for subline in formatted.split("\n")[:5]:
                truncated = subline[: width - 6]
                print(f"{BOX_V}   {truncated:<{width - 6}} {BOX_V}")

    print(f"{BOX_BL}{BOX_H * (width - 2)}{BOX_BR}")


async def show_all_poster_data(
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
            poster_id = await conn.fetchval(
                "SELECT poster_id::text FROM posters ORDER BY created_at DESC LIMIT 1"
            )
            if not poster_id:
                print("\n❌ No posters found in database")
                return

        section_header(f"📋 ALL POSTER DATA ({env_label}) - {poster_id}")

        poster = await conn.fetchrow(
            "SELECT * FROM posters WHERE poster_id = $1", poster_id
        )

        if not poster:
            print(f"\n❌ Poster not found: {poster_id}")
            return

        print_box(
            "🖼️  POSTERS TABLE",
            {
                "poster_id": poster["poster_id"],
                "status": poster["status"],
                "file_path": poster["file_path"],
                "created_at": poster["created_at"],
                "updated_at": poster["updated_at"],
                "enriched_at": poster["enriched_at"],
                "compiled_at": poster["compiled_at"],
                "uploaded_by": poster["uploaded_by"],
                "region": poster["region"],
            },
        )

        print_box(
            "👤 USER INPUTS",
            {
                "user_provided_urls": poster["user_provided_urls"],
                "location_hint": poster["location_hint"],
                "extra_context": poster["extra_context"],
                "ticketing_url": poster["ticketing_url"],
            },
        )

        print_box(
            "👁️  VISION ANALYSIS",
            {
                "vision_status": poster["vision_status"],
                "vision_completed_at": poster["vision_completed_at"],
                "vision_model": poster["vision_model"],
                "overall_theme": poster["overall_theme"],
                "visual_style": poster["visual_style"],
                "atmosphere": poster["atmosphere"],
                "atmosphere_tags": poster["atmosphere_tags"],
                "target_audience": poster["target_audience"],
                "audience_tags": poster["audience_tags"],
                "notable_clues": poster["notable_clues"],
            },
        )

        print_box(
            "📝 TEXT & OCR",
            {
                "poster_text": poster["poster_text"],
                "word_count": poster["word_count"],
                "ocr_confidence": poster["ocr_confidence"],
                "ocr_strategy": poster["ocr_strategy"],
                "text_hash": poster["text_hash"],
            },
        )

        print_box(
            "🌐 WEBSITE",
            {
                "website_url": poster["website_url"],
                "website_source": poster["website_source"],
                "website_content": (
                    poster["website_content"][:200] + "..."
                    if poster["website_content"]
                    else None
                ),
            },
        )

        print_box(
            "💰 PROCESSING",
            {
                "processing_date": poster["processing_date"],
                "total_processing_time": poster["total_processing_time"],
                "enrichment_providers": poster["enrichment_providers"],
                "cost_summary": poster["cost_summary"],
                "failed_reason": poster["failed_reason"],
            },
        )

        print_box(
            "✏️  EDITING",
            {
                "last_edited_by": poster["last_edited_by"],
                "last_edited_at": poster["last_edited_at"],
                "owner_id": poster["owner_id"],
            },
        )

        va = await conn.fetchrow(
            "SELECT * FROM vision_analysis WHERE poster_id = $1", poster_id
        )

        if va:
            print_box(
                "🔬 VISION_ANALYSIS TABLE",
                {
                    "vision_model": va["vision_model"],
                    "prompt_version": va["prompt_version"],
                    "event_type": va["event_type"],
                    "processing_time": va["processing_time"],
                    "is_safe": va["is_safe"],
                    "rejection_reason": va["rejection_reason"],
                    "created_at": va["created_at"],
                },
            )

            if va["context_document"]:
                section_header("📄 CONTEXT DOCUMENT", char="─")
                print(f"\n📏 Length: {len(va['context_document']):,} chars\n")
                print(va["context_document"])

            if va["extracted_entities"]:
                section_header("🏷️  EXTRACTED ENTITIES (from vision)", char="─")
                print(json.dumps(va["extracted_entities"], indent=2))

            if va["extracted_events"]:
                section_header("📅 EXTRACTED EVENTS (from vision)", char="─")
                print(json.dumps(va["extracted_events"], indent=2))

        events = await conn.fetch(
            "SELECT * FROM events WHERE poster_id = $1 ORDER BY event_datetime",
            poster_id,
        )

        if events:
            section_header(f"🎭 EVENTS TABLE ({len(events)} events)")
            for i, evt in enumerate(events, 1):
                print_box(
                    f"Event {i}: {evt['title'] or 'Untitled'}",
                    {
                        "event_id": evt["event_id"],
                        "title": evt["title"],
                        "description": evt["description"],
                        "location": evt["location"],
                        "event_datetime": evt["event_datetime"],
                        "event_end_datetime": evt["event_end_datetime"],
                        "door_time": evt["door_time"],
                        "performers": evt["performers"],
                        "pricing": evt["pricing"],
                        "event_page_url": evt["event_page_url"],
                        "status": evt["status"],
                        "age_restriction": evt["age_restriction"],
                        "is_recurring": evt["is_recurring"],
                        "is_multi_day": evt["is_multi_day"],
                        "is_cancelled": evt["is_cancelled"],
                        "is_sold_out": evt["is_sold_out"],
                    },
                )

        entities = await conn.fetch(
            """SELECT * FROM entities WHERE poster_id = $1
               ORDER BY confidence DESC NULLS LAST""",
            poster_id,
        )

        if entities:
            section_header(f"👥 ENTITIES TABLE ({len(entities)} entities)")
            for ent in entities:
                conf = f"{ent['confidence']:.0%}" if ent["confidence"] else "N/A"
                print_box(
                    f"🎭 {ent['name']} ({ent['entity_type']}, {conf})",
                    {
                        "entity_id": ent["entity_id"],
                        "event_role": ent["event_role"],
                        "is_musical": ent["is_musical"],
                        "description": ent["description"],
                        "search_query": ent["search_query"],
                        "enriched_at": ent["enriched_at"],
                        "enrichment_version": ent["enrichment_version"],
                    },
                )

                if ent["spotify"]:
                    print("    🎵 SPOTIFY:")
                    print_field("data", ent["spotify"], indent=6)

                if ent["google_places"]:
                    print("    📍 GOOGLE PLACES:")
                    print_field("data", ent["google_places"], indent=6)

                if ent["social_media"]:
                    print("    🔗 SOCIAL MEDIA:")
                    print_field("data", ent["social_media"], indent=6)

                if ent["google_kg"]:
                    print("    🧠 KNOWLEDGE GRAPH:")
                    print_field("data", ent["google_kg"], indent=6)

        if poster["compiled_pulse_script"]:
            section_header("📜 COMPILED PULSE SCRIPT")
            print(f"\n📏 Length: {len(poster['compiled_pulse_script']):,} chars")
            print(f"⏰ Compiled: {poster['compiled_at']}\n")
            print(poster["compiled_pulse_script"])

        print("\n" + "═" * 100)
        print(" END OF POSTER DATA")
        print("═" * 100 + "\n")

    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Show ALL poster data from database")
    parser.add_argument("poster_id", nargs="?", help="Poster UUID")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument("--latest", action="store_true", help="Use latest poster")
    args = parser.parse_args()

    if not args.poster_id and not args.latest:
        parser.error("Either poster_id or --latest is required")

    asyncio.run(show_all_poster_data(args.poster_id, args.prod, args.latest))


if __name__ == "__main__":
    main()
