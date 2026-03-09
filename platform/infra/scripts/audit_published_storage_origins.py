#!/usr/bin/env python3
"""Audit published storage values for legacy or foreign hosted origins."""

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict

from local_pulse.shared.database import DatabasePool
from local_pulse.shared.published_storage import (
    iter_allowed_public_storage_base_urls,
    normalize_public_storage_base_url,
)
from local_pulse.shared.settings import settings

from published_storage_db import (
    build_classification_summary,
    classify_storage_row,
    fetch_storage_rows,
)


def _default_legacy_public_base_url(source_bucket: str) -> str | None:
    source_supabase_url = os.getenv("SUPABASE_URL")
    if not source_supabase_url:
        return None
    return f"{source_supabase_url.rstrip('/')}/storage/v1/object/public/{source_bucket}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit published poster/media storage values for legacy or foreign hosted origins.",
    )
    parser.add_argument("--database-url", default=settings.database_url)
    parser.add_argument("--source-bucket", default="posters")
    parser.add_argument("--legacy-public-base-url")
    parser.add_argument("--destination-public-base-url", default=settings.r2_public_url)
    parser.add_argument(
        "--allow-public-base-url",
        action="append",
        default=[],
        help="Additional allowlisted public base URLs that should be treated as valid.",
    )
    parser.add_argument("--allow-legacy", action="store_true")
    parser.add_argument("--allow-foreign", action="store_true")
    parser.add_argument("--sample", type=int, default=5)
    return parser


def _serialize_sample(rows: list[object]) -> list[dict[str, object]]:
    samples: list[dict[str, object]] = []
    for row in rows:
        payload = asdict(row)  # type: ignore[arg-type]
        payload["row"] = {
            "field": payload["row"]["rule"]["name"],
            "row_id": payload["row"]["row_id"],
            "value": payload["row"]["value"],
        }
        samples.append(payload)
    return samples


async def _run(args: argparse.Namespace) -> int:
    database_url = args.database_url
    if not database_url:
        raise ValueError("DATABASE_URL is required")
    if not args.destination_public_base_url:
        raise ValueError(
            "destination public base URL is required; pass --destination-public-base-url or set R2_PUBLIC_URL"
        )

    legacy_public_base_url = args.legacy_public_base_url or _default_legacy_public_base_url(
        args.source_bucket
    )
    legacy_public_base_url = (
        normalize_public_storage_base_url(legacy_public_base_url)
        if legacy_public_base_url
        else None
    )
    destination_public_base_url = normalize_public_storage_base_url(
        args.destination_public_base_url
    )
    allowed_base_urls = iter_allowed_public_storage_base_urls(
        destination_public_base_url,
        settings.poster_cdn_public_url,
        *args.allow_public_base_url,
    )

    pool_manager = DatabasePool(
        database_url=database_url,
        min_size=1,
        max_size=2,
        application_name="audit_published_storage_origins",
    )
    await pool_manager.initialize()
    try:
        async with pool_manager.pool.acquire() as conn:
            rows = await fetch_storage_rows(conn)
        classified = [
            classify_storage_row(
                row,
                allowed_base_urls=allowed_base_urls,
                rewrite_source_base_url=legacy_public_base_url,
                rewrite_destination_base_url=destination_public_base_url,
            )
            for row in rows
        ]
    finally:
        await pool_manager.close()

    summary = build_classification_summary(classified)
    print(json.dumps({"summary": summary}, indent=2, sort_keys=True))

    rewrite_candidates = [row for row in classified if row.status == "rewrite_candidate"]
    foreign_rows = [row for row in classified if row.status == "foreign_hosted"]
    if args.sample:
        print(
            json.dumps(
                {
                    "legacy_sample": _serialize_sample(rewrite_candidates[: args.sample]),
                    "foreign_sample": _serialize_sample(foreign_rows[: args.sample]),
                },
                indent=2,
                sort_keys=True,
            )
        )

    if rewrite_candidates and not args.allow_legacy:
        print("legacy hosted URLs remain in published storage fields", file=sys.stderr)
        return 2
    if foreign_rows and not args.allow_foreign:
        print("foreign hosted URLs remain in published storage fields", file=sys.stderr)
        return 3
    return 0


def main() -> int:
    args = _parser().parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
