#!/usr/bin/env python3
"""Rewrite legacy published storage URLs to the configured R2 public base."""

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict

from local_pulse.shared.database import DatabasePool, database_transaction
from local_pulse.shared.published_storage import (
    iter_allowed_public_storage_base_urls,
    normalize_public_storage_base_url,
)
from local_pulse.shared.settings import settings

from published_storage_db import (
    apply_rewrite_updates,
    build_classification_summary,
    classify_storage_row,
    fetch_storage_rows,
)


def _default_source_public_base_url(source_bucket: str) -> str | None:
    source_supabase_url = os.getenv("SUPABASE_URL")
    if not source_supabase_url:
        return None
    return f"{source_supabase_url.rstrip('/')}/storage/v1/object/public/{source_bucket}"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Rewrite published poster/media URLs from the legacy public origin to R2.",
    )
    parser.add_argument("--database-url", default=settings.database_url)
    parser.add_argument("--source-bucket", default="posters")
    parser.add_argument("--source-public-base-url")
    parser.add_argument("--destination-public-base-url", default=settings.r2_public_url)
    parser.add_argument(
        "--allow-public-base-url",
        action="append",
        default=[],
        help="Additional allowlisted public base URLs that should be treated as already valid.",
    )
    parser.add_argument(
        "--draft-poster-url-action",
        choices=("remove", "rewrite"),
        default="remove",
        help="How to handle poster_drafts.metadata->poster_url rows that still point at the legacy origin.",
    )
    parser.add_argument("--dry-run", action="store_true")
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

    source_public_base_url = args.source_public_base_url or _default_source_public_base_url(
        args.source_bucket
    )
    if not source_public_base_url:
        raise ValueError(
            "source public base URL is required; pass --source-public-base-url or set SUPABASE_URL"
        )
    if not args.destination_public_base_url:
        raise ValueError(
            "destination public base URL is required; pass --destination-public-base-url or set R2_PUBLIC_URL"
        )

    source_public_base_url = normalize_public_storage_base_url(source_public_base_url)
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
        application_name="rewrite_published_storage_origins",
    )
    await pool_manager.initialize()

    try:
        async with pool_manager.pool.acquire() as conn:
            rows = await fetch_storage_rows(conn)
            classified = [
                classify_storage_row(
                    row,
                    allowed_base_urls=allowed_base_urls,
                    rewrite_source_base_url=source_public_base_url,
                    rewrite_destination_base_url=destination_public_base_url,
                    draft_poster_url_action=args.draft_poster_url_action,
                )
                for row in rows
            ]

        summary = build_classification_summary(classified)
        print(json.dumps({"phase": "preflight", "summary": summary}, indent=2, sort_keys=True))

        rewrite_candidates = [row for row in classified if row.status == "rewrite_candidate"]
        foreign_rows = [row for row in classified if row.status == "foreign_hosted"]
        if args.sample:
            print(
                json.dumps(
                    {
                        "rewrite_candidate_sample": _serialize_sample(rewrite_candidates[: args.sample]),
                        "foreign_row_sample": _serialize_sample(foreign_rows[: args.sample]),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )

        if foreign_rows and not args.allow_foreign:
            print(
                "unexpected foreign hosted URLs detected; rerun with --allow-foreign only after inspection",
                file=sys.stderr,
            )
            return 2

        if args.dry_run or not rewrite_candidates:
            return 0

        async with database_transaction(pool_manager.pool) as conn:
            updated_rows = await apply_rewrite_updates(
                conn,
                rewrite_candidates,
                draft_poster_url_action=args.draft_poster_url_action,
            )

        async with pool_manager.pool.acquire() as conn:
            post_rows = await fetch_storage_rows(conn)
            post_classified = [
                classify_storage_row(
                    row,
                    allowed_base_urls=allowed_base_urls,
                    rewrite_source_base_url=source_public_base_url,
                    rewrite_destination_base_url=destination_public_base_url,
                    draft_poster_url_action=args.draft_poster_url_action,
                )
                for row in post_rows
            ]

        post_summary = build_classification_summary(post_classified)
        print(
            json.dumps(
                {
                    "phase": "post-apply",
                    "updated_rows": updated_rows,
                    "summary": post_summary,
                },
                indent=2,
                sort_keys=True,
            )
        )

        remaining_candidates = [row for row in post_classified if row.status == "rewrite_candidate"]
        if remaining_candidates:
            print("rewrite candidates remain after apply", file=sys.stderr)
            return 3

        if any(row.status == "foreign_hosted" for row in post_classified) and not args.allow_foreign:
            print("foreign hosted URLs remain after apply", file=sys.stderr)
            return 4

        return 0
    finally:
        await pool_manager.close()


def main() -> int:
    args = _parser().parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
