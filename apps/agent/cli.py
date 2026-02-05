from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, get_args

from apps.agent.search.models import CandidateType
from apps.agent.util.jsonio import (
    json_dumps,
    parse_optional_string_list,
    print_json,
    read_json_file,
)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m apps.agent.cli",
        description="Agentic Gateway: legacy utilities for debugging and batch helpers (prefer /api/agentic/ingest).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional database URL override. If omitted, shared settings are used.",
    )

    sub = parser.add_subparsers(dest="cmd", required=True)

    # scrape-websites
    p_scrape_batch = sub.add_parser(
        "scrape-websites", help="Batch scrape URLs and synthesize context content"
    )
    p_scrape_batch.add_argument(
        "--urls",
        required=True,
        help="JSON file containing a list of URLs, or a comma-separated string",
    )
    p_scrape_batch.add_argument("--poster-text", default=None, help="Optional poster text")
    p_scrape_batch.add_argument("--poster-id", default=None, help="Optional poster ID for tracking")
    p_scrape_batch.add_argument("--run-id", default=None, help="Optional run ID for tracking")
    p_scrape_batch.add_argument("--stage", default=None, help="Optional stage label")
    p_scrape_batch.add_argument(
        "--mode",
        default=None,
        help="Scrape mode override (exa, llm, hybrid, structured)",
    )

    # update-context
    p_update = sub.add_parser(
        "update-context",
        help="Build or update a context document (builds if context is missing)",
    )
    g3 = p_update.add_mutually_exclusive_group(required=False)
    g3.add_argument("--payload", help="JSON file containing context update payload")
    g3.add_argument("--context", help="Context document as a literal string")
    g3.add_argument("--context-file", help="Path to context document markdown file")
    p_update.add_argument(
        "--entities",
        required=False,
        help="Path to enriched entities JSON (for append-only mode)",
    )
    p_update.add_argument("--out", default=None, help="Write updated context document to file")

    # prepare-media
    p_media = sub.add_parser("prepare-media", help="Validate and probe media from a local path")
    p_media.add_argument("--file-path", required=True, help="Path to media file on disk")
    p_media.add_argument("--filename", default=None, help="Optional filename override")
    p_media.add_argument("--content-type", default=None, help="Optional content-type override")
    p_media.add_argument("--media-type", default=None, help="Optional media type override")
    p_media.add_argument(
        "--transcode",
        action="store_true",
        help="Transcode video input to mp4",
    )
    p_media.add_argument(
        "--extract-poster-frame",
        action="store_true",
        help="Extract a poster frame from video input",
    )
    p_media.add_argument("--out", default=None, help="Write JSON output to file")

    # validate-urls
    p_urls = sub.add_parser("validate-urls", help="Validate and normalize a list of URLs")
    p_urls.add_argument(
        "--urls",
        required=True,
        help="JSON file containing a list of URLs, or a comma-separated string",
    )

    # resolve-venue
    p_venue = sub.add_parser("resolve-venue", help="Resolve venue entity from inputs")
    p_venue.add_argument("--entities", required=True, help="Path to entities JSON")
    p_venue.add_argument("--poster-text", default="", help="Poster text for fallback extraction")
    p_venue.add_argument("--location-hint", default=None, help="Location hint override")
    p_venue.add_argument(
        "--user-urls",
        default=None,
        help="Optional JSON file or comma-separated user URLs",
    )
    p_venue.add_argument("--website-url", default=None, help="Optional website URL")
    p_venue.add_argument("--ticketing-url", default=None, help="Optional ticketing URL")

    # rank-entities
    p_rank_entities = sub.add_parser("rank-entities", help="Rank entities for enrichment")
    p_rank_entities.add_argument("--entities", required=True, help="Path to entities JSON")
    p_rank_entities.add_argument("--max-count", type=int, default=None)
    p_rank_entities.add_argument("--event-title", default="", help="Optional event title")
    p_rank_entities.add_argument(
        "--performers",
        default=None,
        help="Optional JSON file or comma-separated performer names",
    )

    # embed-media
    p_embed = sub.add_parser("embed-media", help="Fetch embeddings for a media file")
    p_embed.add_argument("--file-path", required=True, help="Path to media file on disk")
    p_embed.add_argument("--min-similarity", type=float, default=None)
    p_embed.add_argument("--top-n", type=int, default=None)
    p_embed.add_argument("--run-id", default=None, help="Optional run identifier")
    p_embed.add_argument("--out", default=None, help="Write JSON output to file")

    # stage-media
    p_stage = sub.add_parser("stage-media", help="Stage media in draft storage")
    p_stage.add_argument("--file-path", required=True, help="Path to media file on disk")
    p_stage.add_argument("--run-id", required=True, help="Run identifier for staging")
    p_stage.add_argument("--suffix", default=None, help="Optional suffix override")
    p_stage.add_argument("--preview-path", default=None, help="Optional preview file path")
    p_stage.add_argument("--preview-suffix", default=None, help="Optional preview suffix override")
    p_stage.add_argument("--out", default=None, help="Write JSON output to file")

    # check-duplicates
    p_dupe = sub.add_parser("check-duplicates", help="Select best duplicate match")
    p_dupe.add_argument(
        "--similar-posters",
        required=True,
        help="JSON file containing model service similar_posters list",
    )
    p_dupe.add_argument("--min-similarity", type=float, required=True)

    # moderate-content
    p_moderate = sub.add_parser("moderate-content", help="Check moderation flags in vision output")
    p_moderate.add_argument("--vision", required=True, help="Path to vision JSON")

    # context-match
    p_match = sub.add_parser(
        "context-match",
        help="Run context matcher gate against provider candidates",
    )
    g_match = p_match.add_mutually_exclusive_group(required=True)
    g_match.add_argument("--context-doc", help="Context document as a literal string")
    g_match.add_argument("--context-doc-file", help="Path to context document markdown file")
    p_match.add_argument("--entity", required=True, help="Path to entity JSON")
    p_match.add_argument("--candidates", required=True, help="Path to candidates JSON")
    p_match.add_argument("--poster-id", default=None, help="Optional poster ID")

    # compile-pulse
    p_compile = sub.add_parser(
        "compile-pulse",
        help="Compile Pulse Script from context document (no DB writes)",
    )
    g_compile = p_compile.add_mutually_exclusive_group(required=True)
    g_compile.add_argument("--context-doc", help="Context document as a literal string")
    g_compile.add_argument("--context-doc-file", help="Path to context document markdown file")
    g_guidance = p_compile.add_mutually_exclusive_group(required=False)
    g_guidance.add_argument("--verifier-guidance", help="Verifier guidance as literal string")
    g_guidance.add_argument(
        "--verifier-guidance-file",
        help="Path to verifier guidance markdown file",
    )
    p_compile.add_argument("--run-id", default=None, help="Optional run identifier")
    p_compile.add_argument("--max-tokens", type=int, default=None, help="Max tokens override")
    p_compile.add_argument("--out", default=None, help="Write JSON output to file")

    # enrich-provider
    p_provider = sub.add_parser(
        "enrich-provider",
        help="Enrich entities using a single provider (no DB writes)",
    )
    p_provider.add_argument(
        "--provider",
        required=True,
        help="Provider name (spotify, soundcloud, instagram, event_platform, website_metadata, wikipedia)",
    )
    p_provider.add_argument("--entities", required=True, help="Path to entities JSON")
    p_provider.add_argument("--region", default=None, help="Region override")
    p_provider.add_argument("--location-hint", default=None, help="Location hint override")
    p_provider.add_argument(
        "--user-urls",
        default=None,
        help="Optional JSON file or comma-separated user URLs",
    )
    p_provider.add_argument("--search-context", default=None, help="Search context string")
    p_provider.add_argument("--run-id", default=None, help="Optional run identifier")
    p_provider.add_argument(
        "--force",
        action="store_true",
        help="Bypass cache for provider calls",
    )
    p_provider.add_argument("--out", default=None, help="Write JSON output to file")

    # get-existing-event-types
    sub.add_parser(
        "get-existing-event-types",
        help="List known event types from vision_analysis",
    )

    # register-event-type
    p_register = sub.add_parser("register-event-type", help="Register a new event type")
    p_register.add_argument("--event-type", required=True, help="Event type string")

    # event-types
    sub.add_parser("event-types", help="List known event types from vision_analysis")

    # aggregate-run-metrics
    p_metrics = sub.add_parser(
        "aggregate-run-metrics",
        help="Aggregate run_metrics.json into a daily summary (local-only)",
    )
    p_metrics.add_argument("--date", required=True, help="Date in YYYY-MM-DD format")
    p_metrics.add_argument(
        "--out-dir",
        default="docs/agent_metrics",
        help="Output directory for daily summaries",
    )

    # validate-pulse
    p_val = sub.add_parser(
        "validate-pulse", help="Sanitize + validate pulse script (search_blob extraction)"
    )
    g2 = p_val.add_mutually_exclusive_group(required=True)
    g2.add_argument("--script", help="Pulse script as a literal string")
    g2.add_argument("--script-file", help="Path to file containing pulse script")
    p_val.add_argument("--region", default=None, help="Region for search_blob extraction")

    # build-context
    p_ctx = sub.add_parser("build-context", help="Build the canonical context_document markdown")
    p_ctx.add_argument("--input", required=True, help="JSON file containing context doc inputs")

    # enrich-entities
    p_enrich = sub.add_parser(
        "enrich-entities", help="Enrich entities with optional providers (no DB writes)"
    )
    p_enrich.add_argument(
        "--vision", required=True, help="Path to vision JSON (01_vision_normalized)"
    )
    p_enrich.add_argument("--urls", default=None, help="Optional JSON file of candidate URLs")
    p_enrich.add_argument("--region", default=None, help="Region code override")
    p_enrich.add_argument("--location-hint", default=None, help="Location hint override")
    p_enrich.add_argument("--max-entities", type=int, default=None, help="Max entities to enrich")
    p_enrich.add_argument(
        "--providers",
        default=None,
        help=(
            "Comma-separated provider list (spotify,soundcloud,instagram,event_platform,"
            "website_metadata,wikipedia) or 'none'. Defaults to all providers "
            "(Spotify/SoundCloud only when credentials are set)."
        ),
    )
    p_enrich.add_argument(
        "--use-db-cache",
        action="store_true",
        help="Use DB-backed entity_cache (apply-mode parity; requires database URL)",
    )
    p_enrich.add_argument("--run-id", default=None, help="Optional run identifier for logging")
    p_enrich.add_argument("--out", default=None, help="Write JSON output to file")

    # vision-prompt
    p_vision = sub.add_parser("vision-prompt", help="Build the shared vision prompt template")
    p_vision.add_argument("--context-doc", default="", help="Optional context document")
    p_vision.add_argument("--location-hint", default="", help="Optional location hint")
    p_vision.add_argument("--extra-context", default="", help="Optional extra context")
    p_vision.add_argument(
        "--existing-event-types",
        default="",
        help="Comma-separated existing event types",
    )
    p_vision.add_argument(
        "--current-date",
        default="",
        help="Override current date string",
    )

    # vision-analyze
    p_vision_analyze = sub.add_parser(
        "vision-analyze",
        help="Run vision analysis with the shared prompt template",
    )
    p_vision_analyze.add_argument(
        "--image",
        required=True,
        help="Image path or URL to analyze",
    )
    p_vision_analyze.add_argument("--context-doc", default="", help="Optional context document")
    p_vision_analyze.add_argument("--location-hint", default="", help="Optional location hint")
    p_vision_analyze.add_argument("--extra-context", default="", help="Optional extra context")
    p_vision_analyze.add_argument(
        "--existing-event-types",
        default="",
        help="Comma-separated existing event types",
    )
    p_vision_analyze.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Optional max tokens override",
    )
    p_vision_analyze.add_argument("--poster-id", default=None, help="Optional poster ID")
    p_vision_analyze.add_argument("--run-id", default=None, help="Optional run ID for logging")
    p_vision_analyze.add_argument("--stage", default=None, help="Optional stage label")
    p_vision_analyze.add_argument("--out", default=None, help="Write JSON output to file")

    # search-exa
    p_search = sub.add_parser("search-exa", help="Run Exa search and emit candidates JSON")
    p_search.add_argument("--query", required=True, help="Search query string")
    p_search.add_argument(
        "--candidate-type",
        default="event",
        choices=["event", "ticketing", "entity"],
        help="Candidate type label for ranking",
    )
    p_search.add_argument(
        "--overrides",
        default=None,
        help="Optional JSON file or literal JSON for search overrides",
    )
    p_search.add_argument("--run-id", default=None, help="Optional run identifier for logging")
    p_search.add_argument("--stage", default=None, help="Optional stage label")

    # search-exa-batch
    p_search_batch = sub.add_parser(
        "search-exa-batch", help="Run multiple Exa searches in parallel"
    )
    p_search_batch.add_argument(
        "--queries",
        required=True,
        help="JSON file or literal JSON list of query objects",
    )
    p_search_batch.add_argument(
        "--overrides",
        default=None,
        help="Optional JSON file or literal JSON for search overrides",
    )
    p_search_batch.add_argument(
        "--run-id", default=None, help="Optional run identifier for logging"
    )
    p_search_batch.add_argument(
        "--stage",
        default=None,
        help="Optional default stage label for queries without an explicit stage",
    )

    # rank-candidates
    p_rank = sub.add_parser("rank-candidates", help="Rank search candidates with evidence")
    p_rank.add_argument(
        "--context",
        required=True,
        help="JSON file containing SearchContext payload",
    )
    p_rank.add_argument(
        "--candidates",
        required=True,
        help="JSON file containing candidate list",
    )
    p_rank.add_argument(
        "--candidate-type",
        default="event",
        choices=["event", "ticketing", "entity"],
        help="Candidate type for scoring rules",
    )

    # rank-candidates-batch
    p_rank_batch = sub.add_parser(
        "rank-candidates-batch",
        help="Rank grouped event/ticketing/entity candidates in one pass",
    )
    p_rank_batch.add_argument(
        "--context",
        required=True,
        help="JSON file containing SearchContext payload",
    )
    p_rank_batch.add_argument(
        "--candidates",
        required=True,
        help="JSON file containing grouped candidates (event/ticketing/entity)",
    )

    # build-search-plan
    p_search_plan = sub.add_parser(
        "build-search-plan",
        help="Build a unified SearchContext + query plan from metadata and vision output",
    )
    p_search_plan.add_argument(
        "--metadata",
        required=True,
        help="JSON file containing page metadata payload",
    )
    p_search_plan.add_argument(
        "--vision-result",
        default=None,
        help="Optional JSON file containing vision result payload",
    )
    p_search_plan.add_argument(
        "--location-hint",
        default=None,
        help="Optional location hint string",
    )
    p_search_plan.add_argument(
        "--extra-context",
        default=None,
        help="Optional extra context string",
    )

    # build-inputs (deprecated alias)
    p_inputs = sub.add_parser(
        "build-inputs",
        help="Deprecated: use assemble-ingestion-metadata",
    )
    p_inputs.add_argument(
        "--context",
        required=True,
        help="JSON file containing SearchContext payload",
    )
    p_inputs.add_argument(
        "--event",
        default=None,
        help="Optional JSON file for the selected event candidate",
    )
    p_inputs.add_argument(
        "--ticketing",
        default=None,
        help="Optional JSON file for the selected ticketing candidate",
    )
    p_inputs.add_argument(
        "--entities",
        default=None,
        help="Optional JSON file for selected entity candidates",
    )
    p_inputs.add_argument(
        "--candidate-urls",
        default=None,
        help="Optional JSON file containing candidate URLs to include in extra_context",
    )

    # assemble-ingestion-metadata
    p_ingestion = sub.add_parser(
        "assemble-ingestion-metadata",
        help="Assemble ingestion metadata from context + candidates",
    )
    p_ingestion.add_argument(
        "--context",
        required=True,
        help="JSON file containing SearchContext payload",
    )
    p_ingestion.add_argument(
        "--event",
        default=None,
        help="Optional JSON file for the selected event candidate",
    )
    p_ingestion.add_argument(
        "--ticketing",
        default=None,
        help="Optional JSON file for the selected ticketing candidate",
    )
    p_ingestion.add_argument(
        "--entities",
        default=None,
        help="Optional JSON file for selected entity candidates",
    )
    p_ingestion.add_argument(
        "--candidate-urls",
        default=None,
        help="Optional JSON file containing candidate URLs to include in extra_context",
    )

    # validate-inputs
    p_validate_inputs = sub.add_parser(
        "validate-inputs",
        help="Validate ingestion metadata payload",
    )
    p_validate_inputs.add_argument(
        "--payload",
        required=True,
        help="JSON file containing ingestion metadata fields",
    )

    return parser.parse_args(argv)


async def _cmd_scrape_websites(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.scrape_websites import scrape_websites

    urls = parse_optional_string_list(args.urls) or []

    result = await scrape_websites(
        urls,
        poster_text=args.poster_text,
        poster_id=args.poster_id,
        run_id=args.run_id,
        stage=args.stage,
        mode=args.mode,
    )
    print_json(result)


def _cmd_validate_pulse(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.validate_pulse import validate_pulse_script

    script = args.script
    if args.script_file:
        script = Path(args.script_file).read_text(encoding="utf-8")

    valid, errors, sanitized, blob = validate_pulse_script(script or "", region=args.region)
    print_json(
        {
            "valid": valid,
            "errors": errors,
            "sanitized_script": sanitized,
            "search_blob": blob,
        }
    )


def _cmd_build_context(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.context_doc import build_context_doc_from_inputs

    payload: dict[str, Any] = read_json_file(args.input)
    doc = build_context_doc_from_inputs(**payload)
    print_json({"context_document": doc})


async def _cmd_update_context(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.context_doc import (
        build_context_doc_from_inputs,
        update_context_doc_with_enrichment_async,
    )

    if args.payload:
        payload = read_json_file(args.payload)
        if not isinstance(payload, dict):
            raise ValueError("update-context payload must be a JSON object")

        context_doc = payload.get("context_doc")
        if not context_doc:
            context_doc = build_context_doc_from_inputs(
                poster_text=payload.get("poster_text", "") or "",
                vision_context=payload.get("vision_context"),
                events=payload.get("events"),
                entities=payload.get("entities"),
                scraped_content=payload.get("scraped_content", "") or "",
                user_provided_urls=payload.get("user_provided_urls"),
                location_hint=payload.get("location_hint"),
                extra_context=payload.get("extra_context"),
                enriched_entities=payload.get("enriched_entities"),
                website_url=payload.get("website_url"),
                ticketing_url=payload.get("ticketing_url"),
                event_page_content=payload.get("event_page_content", "") or "",
            )

        enriched_entities = payload.get("enriched_entities")
        if isinstance(enriched_entities, list) and enriched_entities:
            context_doc = await update_context_doc_with_enrichment_async(
                context_doc or "",
                enriched_entities,
            )

        updated = context_doc or ""
    else:
        context_doc = args.context
        if args.context_file:
            context_doc = Path(args.context_file).read_text(encoding="utf-8")

        if not args.entities:
            raise ValueError("update-context requires --entities when --payload is not set")
        entities_payload = read_json_file(args.entities)
        entities = entities_payload if isinstance(entities_payload, list) else []
        updated = await update_context_doc_with_enrichment_async(context_doc or "", entities)

    if args.out:
        Path(args.out).write_text(updated, encoding="utf-8")
    else:
        print_json({"context_document": updated})


async def _cmd_prepare_media(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.media_tools import prepare_media_from_path

    result = await prepare_media_from_path(
        file_path=args.file_path,
        filename=args.filename,
        content_type=args.content_type,
        media_type=args.media_type,
        transcode=bool(args.transcode),
        extract_poster=bool(args.extract_poster_frame),
    )

    if args.out:
        Path(args.out).write_text(json_dumps(result), encoding="utf-8")
    else:
        print_json(result)


def _cmd_validate_urls(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.url_tools import validate_urls

    urls = parse_optional_string_list(args.urls) or []
    result = validate_urls(urls)
    print_json(result)


def _cmd_resolve_venue(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.venue_tools import resolve_venue

    entities_payload = read_json_file(args.entities)
    entities = entities_payload if isinstance(entities_payload, list) else []
    user_urls = parse_optional_string_list(args.user_urls) if args.user_urls else None

    result = resolve_venue(
        entities=entities,
        poster_text=args.poster_text or "",
        location_hint=args.location_hint,
        user_urls=user_urls,
        website_url=args.website_url,
        ticketing_url=args.ticketing_url,
    )
    print_json(result)


def _cmd_rank_entities(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.entity_tools import rank_entities

    entities_payload = read_json_file(args.entities)
    entities = entities_payload if isinstance(entities_payload, list) else []
    performers = parse_optional_string_list(args.performers) if args.performers else None

    ranked = rank_entities(
        entities,
        max_count=args.max_count,
        event_title=args.event_title or "",
        performers=performers,
    )
    print_json(ranked)


async def _cmd_embed_media(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.embedding_tools import embed_media

    result = await embed_media(
        file_path=args.file_path,
        min_similarity=args.min_similarity,
        top_n=args.top_n,
        run_id=args.run_id,
    )
    if args.out:
        Path(args.out).write_text(json_dumps(result), encoding="utf-8")
    else:
        print_json(result)


async def _cmd_stage_media(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.staging_tools import stage_media

    result = await stage_media(
        file_path=args.file_path,
        run_id=args.run_id,
        suffix=args.suffix,
        preview_path=args.preview_path,
        preview_suffix=args.preview_suffix,
    )
    if args.out:
        Path(args.out).write_text(json_dumps(result), encoding="utf-8")
    else:
        print_json(result)


def _cmd_check_duplicates(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.dedupe_tools import check_duplicates

    similar_payload = read_json_file(args.similar_posters)
    similar_posters = similar_payload if isinstance(similar_payload, list) else []
    result = check_duplicates(
        similar_posters,
        min_similarity=float(args.min_similarity),
    )
    print_json(result)


def _cmd_moderate_content(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.moderation_tools import moderate_content

    vision_payload = read_json_file(args.vision)
    vision_result = vision_payload if isinstance(vision_payload, dict) else {}
    result = moderate_content(vision_result)
    print_json(result)


async def _cmd_context_match(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.context_matcher_tools import match_context_candidates

    context_doc = args.context_doc
    if args.context_doc_file:
        context_doc = await asyncio.to_thread(
            Path(args.context_doc_file).read_text, encoding="utf-8"
        )

    entity_payload = read_json_file(args.entity)
    entity = entity_payload if isinstance(entity_payload, dict) else {}
    candidates_payload = read_json_file(args.candidates)
    candidates = candidates_payload if isinstance(candidates_payload, list) else []

    result = await match_context_candidates(
        context_document=context_doc or "",
        entity=entity,
        candidates=candidates,
        poster_id=args.poster_id,
    )
    print_json(result)


async def _cmd_compile_pulse(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.compile_tools import compile_pulse

    context_doc = args.context_doc
    if args.context_doc_file:
        context_doc = await asyncio.to_thread(
            Path(args.context_doc_file).read_text, encoding="utf-8"
        )

    verifier_guidance = args.verifier_guidance
    if args.verifier_guidance_file:
        verifier_guidance = await asyncio.to_thread(
            Path(args.verifier_guidance_file).read_text, encoding="utf-8"
        )

    result = await compile_pulse(
        context_document=context_doc or "",
        verifier_guidance=verifier_guidance,
        run_id=args.run_id,
        max_tokens=args.max_tokens,
    )

    if args.out:
        Path(args.out).write_text(json_dumps(result), encoding="utf-8")
    else:
        print_json(result)


async def _cmd_enrich_provider(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.provider_tools import enrich_entities_with_provider

    provider = str(args.provider or "").strip().lower()
    if not provider:
        raise ValueError("provider is required")

    entities_payload = read_json_file(args.entities)
    user_urls = parse_optional_string_list(args.user_urls) if args.user_urls else None

    result = await enrich_entities_with_provider(
        provider=provider,
        entities=entities_payload,
        region=args.region,
        location_hint=args.location_hint,
        user_urls=user_urls,
        search_context=args.search_context,
        run_id=args.run_id,
        force=bool(args.force),
    )

    if args.out:
        Path(args.out).write_text(json_dumps(result), encoding="utf-8")
    else:
        print_json(result)


async def _cmd_get_existing_event_types(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.event_type_tools import get_existing_event_types

    types = await get_existing_event_types(database_url=args.database_url)
    print_json(types)


async def _cmd_register_event_type(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.event_type_tools import register_event_type

    result = await register_event_type(
        event_type=args.event_type,
        database_url=args.database_url,
    )
    print_json(result)


async def _cmd_enrich_entities(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.enrich_entities import enrich_entities_from_vision

    vision_payload = read_json_file(args.vision)
    urls_payload = parse_optional_string_list(args.urls) if args.urls else None

    providers: set[str] | None = None
    if args.providers is not None:
        raw = str(args.providers).strip().lower()
        if raw in {"", "none", "false", "0"}:
            providers = set()
        else:
            providers = {p.strip() for p in raw.split(",") if p.strip()}

    enriched = await enrich_entities_from_vision(
        vision_payload,
        user_provided_urls=urls_payload,
        region=args.region,
        location_hint=args.location_hint,
        max_entities=args.max_entities,
        providers=providers,
        run_id=args.run_id,
        use_db_cache=bool(args.use_db_cache),
        database_url=args.database_url,
    )

    if args.out:
        Path(args.out).write_text(json_dumps(enriched), encoding="utf-8")
    else:
        print_json(enriched)


def _parse_optional_json(value: str | None) -> Any | None:
    if value is None:
        return None
    raw = value.strip()
    if not raw:
        return None
    path = Path(raw)
    if path.exists():
        return read_json_file(str(path))
    return json.loads(raw)


def _parse_required_json(value: str) -> Any:
    raw = value.strip()
    if not raw:
        raise ValueError("JSON payload is required")
    path = Path(raw)
    if path.exists():
        return read_json_file(str(path))
    return json.loads(raw)


async def _cmd_search_exa(args: argparse.Namespace) -> None:
    from apps.agent.search import candidates_from_exa, exa_search
    from apps.agent.search.overrides import SearchOverrides

    overrides_payload = _parse_optional_json(args.overrides)
    overrides = (
        SearchOverrides.model_validate(overrides_payload) if overrides_payload is not None else None
    )
    response = await exa_search(
        args.query,
        run_id=args.run_id,
        stage=args.stage,
        overrides=overrides,
    )
    candidates = candidates_from_exa(response.results, args.candidate_type)
    print_json([candidate.model_dump() for candidate in candidates])


async def _cmd_search_exa_batch(args: argparse.Namespace) -> None:
    from apps.agent.search import candidates_from_exa, exa_search
    from apps.agent.search.overrides import SearchOverrides

    queries_payload = _parse_required_json(args.queries)
    if not isinstance(queries_payload, list):
        raise ValueError("Queries payload must be a list")

    overrides_payload = _parse_optional_json(args.overrides)
    overrides = (
        SearchOverrides.model_validate(overrides_payload) if overrides_payload is not None else None
    )

    semaphore = asyncio.Semaphore(4)

    async def _run_query(item: Any) -> tuple[str, list[Any], dict[str, Any]]:
        if not isinstance(item, dict):
            raise ValueError("Each query entry must be an object")
        query = str(item.get("query") or "").strip()
        if not query:
            raise ValueError("Each query entry must include a non-empty 'query'")
        candidate_type = item.get("candidate_type") or item.get("candidateType") or "event"
        if candidate_type not in {"event", "ticketing", "entity"}:
            raise ValueError(f"Invalid candidate_type: {candidate_type}")
        stage = item.get("stage") or args.stage
        async with semaphore:
            response = await exa_search(
                query,
                run_id=args.run_id,
                stage=stage,
                overrides=overrides,
            )
        candidates = candidates_from_exa(response.results, candidate_type)
        return (
            candidate_type,
            candidates,
            {
                "query": query,
                "candidate_type": candidate_type,
                "stage": stage,
            },
        )

    results = await asyncio.gather(*[_run_query(item) for item in queries_payload])
    grouped: dict[str, list[Any]] = {"event": [], "ticketing": [], "entity": []}
    query_meta: list[dict[str, Any]] = []

    for candidate_type, candidates, meta in results:
        grouped[candidate_type].extend(candidates)
        query_meta.append(meta)

    def _dedupe(candidates: list[Any]) -> list[Any]:
        seen: set[str] = set()
        unique: list[Any] = []
        for candidate in candidates:
            url = getattr(candidate, "url", "")
            key = url.strip().lower() if isinstance(url, str) else ""
            if not key or key in seen:
                continue
            seen.add(key)
            unique.append(candidate)
        return unique

    output = {
        "event": [candidate.model_dump() for candidate in _dedupe(grouped["event"])],
        "ticketing": [candidate.model_dump() for candidate in _dedupe(grouped["ticketing"])],
        "entity": [candidate.model_dump() for candidate in _dedupe(grouped["entity"])],
        "queries": query_meta,
    }
    print_json(output)


def _cmd_rank_candidates(args: argparse.Namespace) -> None:
    from apps.agent.search import SearchCandidate, SearchContext, rank_candidates

    context_payload = read_json_file(args.context)
    candidates_payload = read_json_file(args.candidates)
    context = SearchContext.model_validate(context_payload)
    normalized_candidates = _normalize_candidates_payload(
        candidates_payload, candidate_type=args.candidate_type
    )
    candidates = [SearchCandidate.model_validate(item) for item in normalized_candidates]
    ranked = rank_candidates(candidates, context, candidate_type=args.candidate_type)
    print_json([candidate.model_dump() for candidate in ranked])


def _cmd_rank_candidates_batch(args: argparse.Namespace) -> None:
    from apps.agent.search import SearchCandidate, SearchContext, rank_candidates_batch

    context_payload = read_json_file(args.context)
    candidates_payload = read_json_file(args.candidates)
    context = SearchContext.model_validate(context_payload)
    if not isinstance(candidates_payload, dict):
        raise ValueError("Candidates payload must be an object with event/ticketing/entity lists")

    event_payload = candidates_payload.get("event")
    ticketing_payload = candidates_payload.get("ticketing")
    entity_payload = candidates_payload.get("entity")

    event_candidates = [
        SearchCandidate.model_validate(item)
        for item in _normalize_candidate_list(event_payload, candidate_type="event")
    ]
    ticketing_candidates = [
        SearchCandidate.model_validate(item)
        for item in _normalize_candidate_list(ticketing_payload, candidate_type="ticketing")
    ]
    entity_candidates = [
        SearchCandidate.model_validate(item)
        for item in _normalize_candidate_list(entity_payload, candidate_type="entity")
    ]

    result = rank_candidates_batch(
        event_candidates=event_candidates,
        ticketing_candidates=ticketing_candidates,
        entity_candidates=entity_candidates,
        context=context,
    )

    ranked = result["ranked"]
    selected = result["selected"]
    output = {
        "ranked": {
            "event": [candidate.model_dump() for candidate in ranked["event"]],
            "ticketing": [candidate.model_dump() for candidate in ranked["ticketing"]],
            "entity": [candidate.model_dump() for candidate in ranked["entity"]],
        },
        "selected": {
            "event": selected["event"].model_dump() if selected["event"] else None,
            "ticketing": selected["ticketing"].model_dump() if selected["ticketing"] else None,
            "entities": [candidate.model_dump() for candidate in selected["entities"]],
        },
        "selection_notes": result["selection_notes"],
    }
    print_json(output)


def _parse_candidate_file(path_value: str | None) -> Any | None:
    if not path_value:
        return None
    payload = read_json_file(path_value)
    return payload


def _normalize_candidates_payload(
    candidates_payload: Any, *, candidate_type: str
) -> list[dict[str, Any]]:
    if not isinstance(candidates_payload, list):
        raise ValueError("Candidates payload must be a list")
    allowed_types = set(get_args(CandidateType))
    if candidate_type not in allowed_types:
        raise ValueError(f"Invalid candidate_type: {candidate_type}")
    normalized: list[dict[str, Any]] = []
    for item in candidates_payload:
        if item is None:
            continue
        if not isinstance(item, dict):
            raise ValueError("Candidate entries must be objects")
        item_type = item.get("candidate_type")
        resolved_type = (
            item_type
            if isinstance(item_type, str) and item_type in allowed_types
            else candidate_type
        )
        normalized_item = _normalize_candidate_payload(item, candidate_type=resolved_type)
        if normalized_item is not None:
            normalized.append(normalized_item)
    return normalized


def _normalize_candidate_payload(
    payload: Any | None, *, candidate_type: str
) -> dict[str, Any] | None:
    if payload is None:
        return None
    if not isinstance(payload, dict):
        return None
    allowed_types = set(get_args(CandidateType))
    if candidate_type not in allowed_types:
        raise ValueError(f"Invalid candidate_type: {candidate_type}")
    url = payload.get("url")
    if not isinstance(url, str) or not url.strip():
        return None
    normalized = {**payload, "candidate_type": candidate_type, "url": url.strip()}
    return normalized


def _normalize_candidate_list(payload: Any | None, *, candidate_type: str) -> list[dict[str, Any]]:
    if not isinstance(payload, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in payload:
        normalized_item = _normalize_candidate_payload(item, candidate_type=candidate_type)
        if normalized_item is not None:
            normalized.append(normalized_item)
    return normalized


def _normalize_candidate_urls(payload: Any | None) -> list[str]:
    if payload is None:
        return []
    if isinstance(payload, str):
        cleaned = payload.strip()
        return [cleaned] if cleaned else []
    if isinstance(payload, list):
        urls: list[str] = []
        for item in payload:
            if item is None:
                continue
            value = str(item).strip()
            if value:
                urls.append(value)
        return urls
    return []


def _cmd_build_inputs(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.input_mapping import build_upload_request_payload
    from apps.agent.search import SearchCandidate, SearchContext

    context_payload = read_json_file(args.context)
    context = SearchContext.model_validate(context_payload)
    event_payload = _normalize_candidate_payload(
        _parse_candidate_file(args.event),
        candidate_type="event",
    )
    ticket_payload = _normalize_candidate_payload(
        _parse_candidate_file(args.ticketing),
        candidate_type="ticketing",
    )
    entities_payload = _parse_candidate_file(args.entities)
    normalized_entities = _normalize_candidate_list(
        entities_payload,
        candidate_type="entity",
    )
    candidate_urls_payload = read_json_file(args.candidate_urls) if args.candidate_urls else None
    candidate_urls = _normalize_candidate_urls(candidate_urls_payload)

    event_candidate = (
        SearchCandidate.model_validate(event_payload) if event_payload is not None else None
    )
    ticketing_candidate = (
        SearchCandidate.model_validate(ticket_payload) if ticket_payload is not None else None
    )
    entity_candidates = [SearchCandidate.model_validate(item) for item in normalized_entities]

    result = build_upload_request_payload(
        context=context,
        event_candidate=event_candidate,
        ticketing_candidate=ticketing_candidate,
        entity_candidates=entity_candidates,
        venue_place_id=None,
        candidate_urls=candidate_urls,
    )
    print_json(result.payload)


def _cmd_build_search_plan(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.context_builder import build_search_context
    from apps.agent.search.query_builder import (
        build_entity_queries,
        build_event_queries,
        build_ticketing_queries,
    )

    metadata = read_json_file(args.metadata)
    vision_result = read_json_file(args.vision_result) if args.vision_result else None
    context = build_search_context(
        metadata,
        vision_result,
        location_hint=args.location_hint,
        extra_context=args.extra_context,
    )

    queries: list[dict[str, str]] = []
    for query in build_event_queries(context)[:3]:
        queries.append({"query": query, "candidateType": "event", "stage": "search_event"})
    for query in build_ticketing_queries(context)[:3]:
        queries.append({"query": query, "candidateType": "ticketing", "stage": "search_ticketing"})
    for query in build_entity_queries(context)[:5]:
        queries.append({"query": query, "candidateType": "entity", "stage": "search_entity"})

    print_json({"context": context.model_dump(), "queries": queries})


def _cmd_validate_inputs(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.tools.ingestion_metadata_tools import validate_inputs

    payload = read_json_file(args.payload)
    result = validate_inputs(payload)
    print_json(result)


def _cmd_vision_prompt(args: argparse.Namespace) -> None:
    from apps.pipeline.enrichment.prompts.vision_prompt import build_vision_prompt

    existing_event_types = [
        item.strip() for item in str(args.existing_event_types or "").split(",") if item.strip()
    ]
    prompt = build_vision_prompt(
        context_doc=args.context_doc or "",
        location_hint=args.location_hint or "",
        extra_context=args.extra_context or "",
        current_date=args.current_date or "",
        existing_event_types=existing_event_types or None,
    )
    print_json({"prompt": prompt})


async def _cmd_vision_analyze(args: argparse.Namespace) -> None:
    from apps.agent.pipeline.vision_tool import run_vision_analysis
    from apps.agent.util.run_artifacts import (
        append_event,
        ensure_run_dir_async,
        write_artifact,
    )

    image_path = str(args.image or "").strip()
    if not image_path:
        raise ValueError("Image path is required")

    existing_event_types = await asyncio.to_thread(
        parse_optional_string_list, args.existing_event_types
    )
    existing_event_types = existing_event_types or []
    result = await run_vision_analysis(
        image_path=image_path,
        context_doc=args.context_doc or "",
        location_hint=args.location_hint or None,
        extra_context=args.extra_context or None,
        existing_event_types=existing_event_types or None,
        max_tokens=args.max_tokens,
        poster_id=args.poster_id,
        run_id=args.run_id,
        stage=args.stage,
    )

    payload = {
        "success": result.success,
        "vision_result": result.vision_result,
        "processing_time": result.processing_time,
        "error": result.error,
    }

    if args.run_id:
        run_dir = await ensure_run_dir_async(args.run_id)
        if result.vision_result is not None:
            await write_artifact(
                run_dir,
                "vision.json",
                result.vision_result,
                artifact_kind="vision",
            )
            await append_event(
                run_dir,
                {"type": "vision_analyzed", "payload": {"processing_time": result.processing_time}},
            )
        else:
            await append_event(
                run_dir,
                {"type": "vision_failed", "payload": {"error": result.error}},
            )

    if args.out:
        await asyncio.to_thread(Path(args.out).write_text, json_dumps(payload), encoding="utf-8")
        return
    print_json(payload)


async def _cmd_event_types(args: argparse.Namespace) -> None:
    from apps.agent.storage.db import get_pool
    from apps.pipeline.enrichment.services.vision_storage import VisionResultStorage

    pool = await get_pool(database_url=args.database_url)
    try:
        storage = VisionResultStorage(pool)
        types = await storage.get_existing_event_types()
        print_json(types)
    finally:
        await pool.close()


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("Invalid date format (expected YYYY-MM-DD)") from exc


def _cmd_aggregate_run_metrics(args: argparse.Namespace) -> None:
    from apps.agent.util.run_artifacts import run_root

    target_date = _parse_date(args.date)
    run_dir = run_root()
    totals = {
        "total_runs": 0,
        "compiled_runs": 0,
        "failed_runs": 0,
        "total_duration_seconds": 0.0,
        "total_search_units": 0,
        "total_contents_units": 0,
        "total_estimated_cost_units": 0.0,
    }

    if run_dir.exists():
        for run_path in run_dir.iterdir():
            metrics_path = run_path / "run_metrics.json"
            if not metrics_path.exists():
                continue
            try:
                payload = json.loads(metrics_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            created_at = payload.get("created_at")
            if not created_at:
                continue
            try:
                created_date = date.fromisoformat(created_at.split("T", 1)[0])
            except ValueError:
                continue
            if created_date != target_date:
                continue

            totals["total_runs"] += 1
            status = payload.get("status")
            if status == "compiled":
                totals["compiled_runs"] += 1
            elif status == "failed":
                totals["failed_runs"] += 1

            totals["total_duration_seconds"] += float(payload.get("duration_seconds") or 0.0)
            metrics = payload.get("metrics") or {}
            totals["total_search_units"] += int(metrics.get("search_units") or 0)
            totals["total_contents_units"] += int(metrics.get("contents_units") or 0)
            totals["total_estimated_cost_units"] += float(
                metrics.get("estimated_cost_units") or 0.0
            )

    average_duration = 0.0
    if totals["total_runs"] > 0:
        average_duration = totals["total_duration_seconds"] / totals["total_runs"]

    summary = {
        "date": target_date.isoformat(),
        "total_runs": totals["total_runs"],
        "compiled_runs": totals["compiled_runs"],
        "failed_runs": totals["failed_runs"],
        "avg_duration_seconds": round(average_duration, 2),
        "total_search_units": totals["total_search_units"],
        "total_contents_units": totals["total_contents_units"],
        "total_estimated_cost_units": round(totals["total_estimated_cost_units"], 2),
    }

    output_dir = Path(args.out_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{target_date.isoformat()}.json"
    output_path.write_text(json_dumps(summary), encoding="utf-8")
    print_json(summary)


async def main_async(argv: list[str]) -> None:
    args = _parse_args(argv)

    if args.cmd == "scrape-websites":
        await _cmd_scrape_websites(args)
        return
    if args.cmd == "validate-pulse":
        _cmd_validate_pulse(args)
        return
    if args.cmd == "build-context":
        _cmd_build_context(args)
        return
    if args.cmd == "update-context":
        await _cmd_update_context(args)
        return
    if args.cmd == "prepare-media":
        await _cmd_prepare_media(args)
        return
    if args.cmd == "embed-media":
        await _cmd_embed_media(args)
        return
    if args.cmd == "stage-media":
        await _cmd_stage_media(args)
        return
    if args.cmd == "check-duplicates":
        _cmd_check_duplicates(args)
        return
    if args.cmd == "validate-urls":
        _cmd_validate_urls(args)
        return
    if args.cmd == "resolve-venue":
        _cmd_resolve_venue(args)
        return
    if args.cmd == "rank-entities":
        _cmd_rank_entities(args)
        return
    if args.cmd == "moderate-content":
        _cmd_moderate_content(args)
        return
    if args.cmd == "context-match":
        await _cmd_context_match(args)
        return
    if args.cmd == "compile-pulse":
        await _cmd_compile_pulse(args)
        return
    if args.cmd == "enrich-provider":
        await _cmd_enrich_provider(args)
        return
    if args.cmd == "get-existing-event-types":
        await _cmd_get_existing_event_types(args)
        return
    if args.cmd == "register-event-type":
        await _cmd_register_event_type(args)
        return
    if args.cmd == "enrich-entities":
        await _cmd_enrich_entities(args)
        return
    if args.cmd == "search-exa-batch":
        await _cmd_search_exa_batch(args)
        return
    if args.cmd == "search-exa":
        await _cmd_search_exa(args)
        return
    if args.cmd == "rank-candidates":
        _cmd_rank_candidates(args)
        return
    if args.cmd == "rank-candidates-batch":
        _cmd_rank_candidates_batch(args)
        return
    if args.cmd == "build-search-plan":
        _cmd_build_search_plan(args)
        return
    if args.cmd in {"build-inputs", "assemble-ingestion-metadata"}:
        _cmd_build_inputs(args)
        return
    if args.cmd == "validate-inputs":
        _cmd_validate_inputs(args)
        return
    if args.cmd == "vision-prompt":
        _cmd_vision_prompt(args)
        return
    if args.cmd == "vision-analyze":
        await _cmd_vision_analyze(args)
        return
    if args.cmd == "event-types":
        await _cmd_event_types(args)
        return
    if args.cmd == "aggregate-run-metrics":
        _cmd_aggregate_run_metrics(args)
        return
    raise SystemExit(f"Unknown command: {args.cmd}")


def main() -> None:
    try:
        asyncio.run(main_async(sys.argv[1:]))
    except KeyboardInterrupt:
        raise


if __name__ == "__main__":
    main()
