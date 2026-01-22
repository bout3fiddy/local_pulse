from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import Any

from apps.agentic_gateway.apply_packet import apply_agentic_packet
from apps.agentic_gateway.context_doc import build_context_doc_from_inputs
from apps.agentic_gateway.create_poster import create_poster_from_image
from apps.agentic_gateway.db import get_pool
from apps.agentic_gateway.jsonio import print_json, read_json_file, read_json_stdin
from apps.agentic_gateway.moondream_extract import moondream_extract
from apps.agentic_gateway.read_bundle import read_poster_bundle
from apps.agentic_gateway.schemas import AgenticPacket
from apps.agentic_gateway.scrape_url import scrape_url
from apps.agentic_gateway.validate_pulse import validate_pulse_script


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

    # apply
    p_apply = sub.add_parser("apply", help="Apply an AgenticPacket JSON to the DB")
    g = p_apply.add_mutually_exclusive_group(required=True)
    g.add_argument("--packet", help="Path to AgenticPacket JSON")
    g.add_argument("--stdin", action="store_true", help="Read AgenticPacket JSON from stdin")

    # get-bundle
    p_get = sub.add_parser(
        "get-bundle", help="Dump posters + poster_media + vision + events + entities"
    )
    p_get.add_argument("--poster-id", required=True)

    # scrape-url
    p_scrape = sub.add_parser("scrape-url", help="Fetch + extract a URL deterministically")
    p_scrape.add_argument("--url", required=True)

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

    # moondream-extract
    p_md = sub.add_parser("moondream-extract", help="Run local moondream queries against an image")
    p_md.add_argument("--image", required=True)
    p_md.add_argument(
        "--endpoint",
        default="http://localhost:2020/v1",
        help="Moondream Station endpoint (default http://localhost:2020/v1)",
    )

    return parser.parse_args(argv)


async def _cmd_create(args: argparse.Namespace) -> None:
    pool = await get_pool(database_url=args.database_url)
    try:
        result = await create_poster_from_image(
            pool=pool,
            image_path=args.image,
            uploaded_by=args.uploaded_by,
            published=bool(args.published),
            similarity_threshold=args.similarity_threshold,
            force_new=bool(args.force_new),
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
    payload = read_json_stdin() if args.stdin else read_json_file(args.packet)
    packet = AgenticPacket.model_validate(payload)

    pool = await get_pool(database_url=args.database_url)
    try:
        out = await apply_agentic_packet(pool, packet)
        print_json(out)
    finally:
        await pool.close()


async def _cmd_get_bundle(args: argparse.Namespace) -> None:
    pool = await get_pool(database_url=args.database_url)
    try:
        bundle = await read_poster_bundle(pool, poster_id=args.poster_id)
        print_json(bundle)
    finally:
        await pool.close()


async def _cmd_scrape_url(args: argparse.Namespace) -> None:
    result = await scrape_url(args.url)
    print_json(result)


def _cmd_validate_pulse(args: argparse.Namespace) -> None:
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
    payload: dict[str, Any] = read_json_file(args.input)
    doc = build_context_doc_from_inputs(**payload)
    print_json({"context_document": doc})


def _cmd_moondream(args: argparse.Namespace) -> None:
    out = moondream_extract(image_path=args.image, endpoint=args.endpoint)
    print_json(out)


async def main_async(argv: list[str]) -> None:
    args = _parse_args(argv)

    if args.cmd == "create-poster":
        await _cmd_create(args)
        return
    if args.cmd == "apply":
        await _cmd_apply(args)
        return
    if args.cmd == "get-bundle":
        await _cmd_get_bundle(args)
        return
    if args.cmd == "scrape-url":
        await _cmd_scrape_url(args)
        return
    if args.cmd == "validate-pulse":
        _cmd_validate_pulse(args)
        return
    if args.cmd == "build-context":
        _cmd_build_context(args)
        return
    if args.cmd == "moondream-extract":
        _cmd_moondream(args)
        return

    raise SystemExit(f"Unknown command: {args.cmd}")


def main() -> None:
    try:
        asyncio.run(main_async(sys.argv[1:]))
    except KeyboardInterrupt:
        raise


if __name__ == "__main__":
    main()
