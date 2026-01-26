from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from apps.agentic_gateway.util.jsonio import (
    json_dumps,
    parse_optional_string_list,
    print_json,
    read_json_file,
    read_json_stdin,
)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m apps.agentic_gateway.cli",
        description="Agentic Gateway: deterministic entrypoints for an admin-only agentic ingestion pipeline.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Optional database URL override. If omitted, shared settings are used.",
    )

    sub = parser.add_subparsers(dest="cmd", required=True)

    # create-poster
    p_create = sub.add_parser(
        "create-poster", help="Insert poster + poster_media without triggering enrichment"
    )
    p_create.add_argument("--image", required=True, help="Path to poster image")
    p_create.add_argument(
        "--uploaded-by", required=True, help="Admin email (used for ownership in prod UI)"
    )
    p_create.add_argument(
        "--published", action="store_true", help="Set posters.published = TRUE (if column exists)"
    )
    p_create.add_argument(
        "--similarity-threshold",
        type=float,
        default=None,
        help="Override similarity threshold for duplicate detection (default from settings)",
    )
    p_create.add_argument(
        "--force-new", action="store_true", help="Force insert even if duplicate is detected"
    )
    p_create.add_argument(
        "--user-urls",
        default=None,
        help="Optional JSON file containing user-provided URLs or a comma-separated list",
    )
    p_create.add_argument(
        "--location-hint",
        default=None,
        help="Optional location hint for venue/region derivation",
    )
    p_create.add_argument(
        "--venue-place-id",
        default=None,
        help="Optional Google Places place_id (used for venue_data)",
    )
    p_create.add_argument(
        "--extra-context",
        default=None,
        help="Optional extra context to store on the poster",
    )
    p_create.add_argument(
        "--ticketing-url",
        default=None,
        help="Optional ticketing URL to store on the poster",
    )
    p_create.add_argument(
        "--vision-model",
        default=None,
        help="Optional vision model label to store on posters.vision_model",
    )

    # apply
    p_apply = sub.add_parser("apply", help="Apply an AgenticPacket JSON to the DB")
    g = p_apply.add_mutually_exclusive_group(required=True)
    g.add_argument("--packet", help="Path to AgenticPacket JSON")
    g.add_argument("--stdin", action="store_true", help="Read AgenticPacket JSON from stdin")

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

    # update-context
    p_update = sub.add_parser(
        "update-context", help="Append enrichment sections to a context document"
    )
    g3 = p_update.add_mutually_exclusive_group(required=True)
    g3.add_argument("--context", help="Context document as a literal string")
    g3.add_argument("--context-file", help="Path to context document markdown file")
    p_update.add_argument("--entities", required=True, help="Path to enriched entities JSON")
    p_update.add_argument("--out", default=None, help="Write updated context document to file")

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
        default="docs/agentic_gateway_metrics",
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
        "enrich-entities", help="Enrich entities with Spotify/SoundCloud (no DB writes)"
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
        help="Comma-separated provider list (spotify,soundcloud) or 'none'",
    )
    p_enrich.add_argument(
        "--use-db-cache",
        action="store_true",
        help="Use DB-backed entity_cache (apply-mode parity; requires database URL)",
    )
    p_enrich.add_argument("--run-id", default=None, help="Optional run identifier for logging")
    p_enrich.add_argument("--out", default=None, help="Write JSON output to file")

    return parser.parse_args(argv)


async def _cmd_create(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.create_poster import create_poster_from_image
    from apps.agentic_gateway.storage.db import get_pool

    pool = await get_pool(database_url=args.database_url)
    try:
        user_urls = parse_optional_string_list(args.user_urls)

        result = await create_poster_from_image(
            pool=pool,
            image_path=args.image,
            uploaded_by=args.uploaded_by,
            published=bool(args.published),
            similarity_threshold=args.similarity_threshold,
            force_new=bool(args.force_new),
            user_provided_urls=user_urls,
            location_hint=args.location_hint,
            venue_place_id=args.venue_place_id,
            extra_context=args.extra_context,
            ticketing_url=args.ticketing_url,
            vision_model=args.vision_model,
        )
        print_json(
            {
                "poster_id": result.poster_id,
                "duplicate": result.duplicate,
                "existing_poster_id": result.existing_poster_id,
                "similarity": result.similarity,
                "poster_url": result.poster_url,
                "qr_url": result.qr_url,
                "similar_posters": result.similar_posters,
                "status": result.status,
            }
        )
    finally:
        await pool.close()


async def _cmd_apply(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.apply_packet import apply_agentic_packet
    from apps.agentic_gateway.models.schemas import AgenticPacket
    from apps.agentic_gateway.storage.db import get_pool

    payload = read_json_stdin() if args.stdin else read_json_file(args.packet)
    packet = AgenticPacket.model_validate(payload)

    pool = await get_pool(database_url=args.database_url)
    try:
        out = await apply_agentic_packet(pool, packet)
        print_json(out)
    finally:
        await pool.close()


async def _cmd_scrape_websites(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.scrape_websites import scrape_websites

    urls = parse_optional_string_list(args.urls) or []

    result = await scrape_websites(
        urls,
        poster_text=args.poster_text,
        poster_id=args.poster_id,
        run_id=args.run_id,
        stage=args.stage,
    )
    print_json(result)


def _cmd_validate_pulse(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.validate_pulse import validate_pulse_script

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
    from apps.agentic_gateway.gateway.context_doc import build_context_doc_from_inputs

    payload: dict[str, Any] = read_json_file(args.input)
    doc = build_context_doc_from_inputs(**payload)
    print_json({"context_document": doc})


async def _cmd_update_context(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.context_doc import update_context_doc_with_enrichment_async

    context_doc = args.context
    if args.context_file:
        context_doc = Path(args.context_file).read_text(encoding="utf-8")

    entities_payload = read_json_file(args.entities)
    entities = entities_payload if isinstance(entities_payload, list) else []

    updated = await update_context_doc_with_enrichment_async(context_doc or "", entities)

    if args.out:
        Path(args.out).write_text(updated, encoding="utf-8")
    else:
        print_json({"context_document": updated})


async def _cmd_enrich_entities(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.gateway.enrich_entities import enrich_entities_from_vision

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


async def _cmd_event_types(args: argparse.Namespace) -> None:
    from apps.agentic_gateway.storage.db import get_pool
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
    from apps.agentic_gateway.util.run_artifacts import run_root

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

    if args.cmd == "create-poster":
        await _cmd_create(args)
        return
    if args.cmd == "apply":
        await _cmd_apply(args)
        return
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
    if args.cmd == "enrich-entities":
        await _cmd_enrich_entities(args)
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
