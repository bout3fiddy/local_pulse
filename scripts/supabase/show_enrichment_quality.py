#!/usr/bin/env python3
"""
Diagnose enrichment quality for a poster - shows what was found vs missing.

Usage:
    poetry run python scripts/supabase/show_enrichment_quality.py --latest --prod
    poetry run python scripts/supabase/show_enrichment_quality.py <poster_id> --prod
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


def get_database_url(use_prod: bool) -> str:
    env_var = "SUPABASE_DATABASE_URL_PROD" if use_prod else "SUPABASE_DATABASE_URL"
    url = os.getenv(env_var)
    if not url:
        raise ValueError(f"{env_var} not set in environment.")
    return url


def score_bar(score: float, width: int = 20) -> str:
    filled = int(score * width)
    return f"[{'█' * filled}{'░' * (width - filled)}] {score:.0%}"


def check_field(value: Any) -> tuple[str, str]:
    if value is None:
        return "❌", "missing"
    if isinstance(value, str) and len(value.strip()) == 0:
        return "⚠️", "empty"
    if isinstance(value, list) and len(value) == 0:
        return "⚠️", "empty list"
    if isinstance(value, dict) and len(value) == 0:
        return "⚠️", "empty dict"
    return "✅", "present"


async def show_enrichment_quality(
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
                print("\n❌ No posters found")
                return

        print(f"\n{'═' * 80}")
        print(f" 🔬 ENRICHMENT QUALITY REPORT ({env_label})")
        print(f" 📋 Poster: {poster_id}")
        print(f"{'═' * 80}")

        poster = await conn.fetchrow(
            "SELECT * FROM posters WHERE poster_id = $1", poster_id
        )

        if not poster:
            print(f"\n❌ Poster not found: {poster_id}")
            return

        print(f"\n📊 STATUS: {poster['status']}")
        print(f"⏰ Created: {poster['created_at']}")
        print(f"⏰ Enriched: {poster['enriched_at'] or 'Not yet'}")
        print(f"⏰ Compiled: {poster['compiled_at'] or 'Not yet'}")

        print(f"\n{'─' * 80}")
        print(" 👤 USER INPUTS")
        print(f"{'─' * 80}")

        user_inputs = [
            ("user_provided_urls", poster["user_provided_urls"]),
            ("location_hint", poster["location_hint"]),
            ("extra_context", poster["extra_context"]),
            ("ticketing_url", poster["ticketing_url"]),
        ]

        user_score = 0
        for field, value in user_inputs:
            icon, status = check_field(value)
            if status == "present":
                user_score += 1
            preview = ""
            if value:
                if isinstance(value, list):
                    preview = f" → {len(value)} items"
                elif isinstance(value, str):
                    preview = f" → {value[:40]}..." if len(value) > 40 else f" → {value}"
            print(f"  {icon} {field}: {status}{preview}")

        print(f"\n  Score: {score_bar(user_score / len(user_inputs))}")

        print(f"\n{'─' * 80}")
        print(" 👁️  VISION ANALYSIS")
        print(f"{'─' * 80}")

        vision_fields = [
            ("vision_status", poster["vision_status"]),
            ("overall_theme", poster["overall_theme"]),
            ("visual_style", poster["visual_style"]),
            ("atmosphere_tags", poster["atmosphere_tags"]),
            ("audience_tags", poster["audience_tags"]),
            ("poster_text", poster["poster_text"]),
            ("website_url", poster["website_url"]),
        ]

        vision_score = 0
        for field, value in vision_fields:
            icon, status = check_field(value)
            if status == "present":
                vision_score += 1
            print(f"  {icon} {field}: {status}")

        print(f"\n  Score: {score_bar(vision_score / len(vision_fields))}")

        va = await conn.fetchrow(
            "SELECT * FROM vision_analysis WHERE poster_id = $1", poster_id
        )

        if va:
            print(f"\n{'─' * 80}")
            print(" 📄 CONTEXT DOCUMENT")
            print(f"{'─' * 80}")

            cd = va["context_document"]
            if cd:
                print(f"  ✅ Length: {len(cd):,} characters")
                sections = ["EVENT SUMMARY", "POSTER TEXT", "USER-PROVIDED CONTEXT",
                           "EXTERNAL CONTEXT", "ENTITIES", "SPOTIFY"]
                for section in sections:
                    if section in cd:
                        print(f"     ✅ Has {section}")
                    else:
                        print(f"     ❌ Missing {section}")
            else:
                print("  ❌ No context document")

        events = await conn.fetch(
            "SELECT * FROM events WHERE poster_id = $1", poster_id
        )

        print(f"\n{'─' * 80}")
        print(f" 🎭 EVENTS ({len(events)} found)")
        print(f"{'─' * 80}")

        if events:
            for evt in events:
                event_fields = [
                    ("title", evt["title"]),
                    ("description", evt["description"]),
                    ("location", evt["location"]),
                    ("event_datetime", evt["event_datetime"]),
                    ("performers", evt["performers"]),
                    ("pricing", evt["pricing"]),
                ]
                evt_score = sum(1 for _, v in event_fields if check_field(v)[0] == "✅")
                print(f"\n  📅 {evt['title'] or 'Untitled'}")
                print(f"     Score: {score_bar(evt_score / len(event_fields), 15)}")
                for field, value in event_fields:
                    icon, _ = check_field(value)
                    print(f"     {icon} {field}")
        else:
            print("  ❌ No events extracted")

        entities = await conn.fetch(
            "SELECT * FROM entities WHERE poster_id = $1 ORDER BY confidence DESC",
            poster_id,
        )

        print(f"\n{'─' * 80}")
        print(f" 👥 ENTITIES ({len(entities)} found)")
        print(f"{'─' * 80}")

        if entities:
            enrichment_stats = {
                "spotify": 0,
                "google_places": 0,
                "social_media": 0,
                "google_kg": 0,
            }

            for ent in entities:
                conf = f"{ent['confidence']:.0%}" if ent["confidence"] else "?"
                print(f"\n  🎭 {ent['name']} ({ent['entity_type']}, {conf})")
                print(f"     Role: {ent['event_role'] or 'N/A'}")

                enrichments = [
                    ("spotify", ent["spotify"], "🎵"),
                    ("google_places", ent["google_places"], "📍"),
                    ("social_media", ent["social_media"], "🔗"),
                    ("google_kg", ent["google_kg"], "🧠"),
                ]

                for key, value, icon in enrichments:
                    if value and len(value) > 0:
                        enrichment_stats[key] += 1
                        if key == "spotify" and isinstance(value, dict):
                            followers = value.get("followers", "?")
                            popularity = value.get("popularity", "?")
                            print(f"     ✅ {icon} {key}: {followers} followers, {popularity}/100")
                        elif key == "google_places" and isinstance(value, dict):
                            rating = value.get("rating", "?")
                            print(f"     ✅ {icon} {key}: rating {rating}")
                        else:
                            print(f"     ✅ {icon} {key}")
                    else:
                        print(f"     ❌ {icon} {key}")

            print(f"\n  📊 ENRICHMENT COVERAGE:")
            for key, count in enrichment_stats.items():
                pct = count / len(entities) if entities else 0
                print(f"     {key}: {count}/{len(entities)} entities {score_bar(pct, 10)}")
        else:
            print("  ❌ No entities extracted")

        print(f"\n{'─' * 80}")
        print(" 📜 PULSE SCRIPT")
        print(f"{'─' * 80}")

        if poster["compiled_pulse_script"]:
            script = poster["compiled_pulse_script"]
            print(f"  ✅ Compiled: {len(script):,} characters")
            entity_refs = script.count("@artist") + script.count("@venue")
            print(f"     Entity references: {entity_refs}")
            print(f"     Has lineup section: {'## Lineup' in script}")
            print(f"     Has event details: {'## Event Details' in script}")
        else:
            print("  ❌ Not compiled yet")

        cost = poster["cost_summary"]
        if cost:
            print(f"\n{'─' * 80}")
            print(" 💰 COST SUMMARY")
            print(f"{'─' * 80}")
            print(f"  {json.dumps(cost, indent=2)}")

        print(f"\n{'═' * 80}")
        print(" END OF QUALITY REPORT")
        print(f"{'═' * 80}\n")

    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose enrichment quality")
    parser.add_argument("poster_id", nargs="?", help="Poster UUID")
    parser.add_argument("--prod", action="store_true", help="Use production database")
    parser.add_argument("--latest", action="store_true", help="Use latest poster")
    args = parser.parse_args()

    if not args.poster_id and not args.latest:
        parser.error("Either poster_id or --latest is required")

    asyncio.run(show_enrichment_quality(args.poster_id, args.prod, args.latest))


if __name__ == "__main__":
    main()
