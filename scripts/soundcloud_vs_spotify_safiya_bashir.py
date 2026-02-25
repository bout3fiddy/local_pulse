"""Compare SoundCloud vs Spotify enrichment outputs for Safiya Bashir."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

import asyncpg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from local_pulse.integrations.openrouter.client import OpenRouterClient
from local_pulse.pipeline.enrichment.extractors.soundcloud_extractor import SoundCloudExtractor
from local_pulse.pipeline.enrichment.extractors.spotify_extractor import SpotifyExtractor
from local_pulse.pipeline.enrichment.services.context_matcher_gate import ContextMatcherGate
from local_pulse.pipeline.enrichment.services.entity_validator import EntityValidator
from local_pulse.pipeline.enrichment.services.soundcloud_provider import SoundCloudEnrichmentProvider
from local_pulse.pipeline.enrichment.services.spotify_provider import SpotifyEnrichmentProvider
from local_pulse.shared.settings import settings


def _pretty(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)


async def _load_context_doc_from_db(poster_id: str | None = None) -> tuple[str, str] | None:
    db_url = (
        settings.supabase_database_url
        or os.getenv("SUPABASE_DB_URL")
        or os.getenv("DATABASE_URL")
    )
    if not db_url:
        raise RuntimeError("Missing database URL (SUPABASE_DB_URL or DATABASE_URL).")

    query = """
        SELECT poster_id, context_document
        FROM vision_analysis
        WHERE context_document IS NOT NULL
        {filter_clause}
        ORDER BY updated_at DESC NULLS LAST
        LIMIT 1
    """
    filter_clause = ""
    params: list[Any] = []
    if poster_id:
        filter_clause = "AND poster_id = $1"
        params.append(poster_id)

    sql = query.format(filter_clause=filter_clause)
    conn = await asyncpg.connect(db_url)
    try:
        row = await conn.fetchrow(sql, *params)
    finally:
        await conn.close()

    if not row:
        return None
    return str(row["poster_id"]), row["context_document"]


def _strip_existing_enrichment_sections(document: str) -> str:
    headliner_pattern = re.compile(r"\n\n=== HEADLINER ===.*?(?=\n\n===|\Z)", re.DOTALL)
    spotify_pattern = re.compile(r"\n\n=== SPOTIFY: .*?(?=\n\n===|\Z)", re.DOTALL)
    soundcloud_pattern = re.compile(r"\n\n=== SOUNDCLOUD: .*?(?=\n\n===|\Z)", re.DOTALL)
    updated = headliner_pattern.sub("", document)
    updated = spotify_pattern.sub("", updated)
    updated = soundcloud_pattern.sub("", updated)
    return updated.strip()


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="Safiya Bashir")
    parser.add_argument("--soundcloud-url", default="")
    args = parser.parse_args()

    entity = {
        "name": args.name,
        "entity_type": "Performer",
        "known_urls": {"soundcloud": args.soundcloud_url} if args.soundcloud_url else {},
        "user_provided_urls": [args.soundcloud_url] if args.soundcloud_url else [],
    }

    validator = EntityValidator()

    spotify_result = None
    if settings.spotify_client_id and settings.spotify_client_secret:
        spotify_extractor = SpotifyExtractor(
            client_id=settings.spotify_client_id,
            client_secret=settings.spotify_client_secret,
        )
        spotify_provider = SpotifyEnrichmentProvider(
            spotify_extractor=spotify_extractor,
            entity_validator=validator,
        )
        spotify_result = await spotify_provider.enrich(entity)
    else:
        print("Spotify credentials not configured; skipping Spotify lookup.")

    soundcloud_result = None
    if settings.soundcloud_client_id and settings.soundcloud_client_secret:
        soundcloud_extractor = SoundCloudExtractor(
            client_id=settings.soundcloud_client_id,
            client_secret=settings.soundcloud_client_secret,
        )
        soundcloud_provider = SoundCloudEnrichmentProvider(
            soundcloud_extractor=soundcloud_extractor,
            entity_validator=validator,
        )
        soundcloud_result = await soundcloud_provider.enrich(entity)
    else:
        print("SoundCloud credentials not configured; skipping SoundCloud lookup.")

    base_context_doc = ""
    result = await _load_context_doc_from_db()
    if not result:
        raise RuntimeError("No context document found in vision_analysis.")
    poster_id, base_context_doc = result
    context_doc = _strip_existing_enrichment_sections(base_context_doc)
    spotify_data = spotify_result.provider_data if spotify_result else {}
    soundcloud_data = soundcloud_result.provider_data if soundcloud_result else {}

    spotify_candidates_payloads = (
        spotify_data.get("candidates", []) if isinstance(spotify_data, dict) else []
    )
    soundcloud_candidates_payloads = (
        soundcloud_data.get("candidates", []) if isinstance(soundcloud_data, dict) else []
    )

    allowed_indexes: list[int] | None = None
    if spotify_candidates_payloads and soundcloud_candidates_payloads and settings.openrouter_api_key:
        selector_client = OpenRouterClient(
            api_key=settings.openrouter_api_key,
            model=settings.matcher_model,
        )
        matcher_gate = ContextMatcherGate(selector_client)
        candidate_bundle = (
            [{"provider": "spotify", "payload": c} for c in spotify_candidates_payloads]
            + [{"provider": "soundcloud", "payload": c} for c in soundcloud_candidates_payloads]
        )
        print("\n=== Candidates (Resolved Summaries) ===")
        for idx, candidate in enumerate(candidate_bundle):
            summary = matcher_gate._summarize_candidate(candidate)
            print(f"[{idx}]")
            print(_pretty(summary))
        prompt, _ = matcher_gate.build_prompt(
            context_document=context_doc,
            entity=entity,
            candidates=candidate_bundle,
        )
        print("\n=== Matcher Input (Context Only) ===")
        print(context_doc)
        allowed_indexes = await matcher_gate.match_candidates(
            context_document=context_doc,
            entity=entity,
            candidates=candidate_bundle,
        )

    if spotify_candidates_payloads and soundcloud_candidates_payloads:
        print("\n=== Matcher Output ===")
        print(allowed_indexes if allowed_indexes is not None else "(matcher not invoked)")

    if allowed_indexes:
        print("\n=== Matcher Output (Resolved) ===")
        for idx in allowed_indexes:
            if idx < 0 or idx >= len(candidate_bundle):
                continue
            summary = matcher_gate._summarize_candidate(candidate_bundle[idx])
            print(f"[{idx}]")
            print(_pretty(summary))

    # The LLM selector is a gate; do not fall back to match-score selection.
    # This script only shows what would be appended to the context document.


if __name__ == "__main__":
    asyncio.run(main())
