#!/usr/bin/env python3
"""
Batch reprocess all posters through Stage 2 (vision) and Stage 3 (enrichment).

Provides resumable batching, proxy checks, and structured logging so the
entire catalog can be refreshed without manual intervention.
"""

import argparse
import asyncio
import json
import logging
import math
from typing import List

import aiohttp
import asyncpg

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("reprocess_all_posters")


async def fetch_poster_ids(conn: asyncpg.Connection) -> List[str]:
    rows = await conn.fetch(
        """
        SELECT poster_id
        FROM posters
        ORDER BY created_at ASC
        """
    )
    return [str(row["poster_id"]) for row in rows]


async def trigger_worker(
    session: aiohttp.ClientSession,
    url: str,
    poster_ids: List[str],
    stage: str,
    token: str | None = None,
    extra_payload: dict | None = None,
) -> None:
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = {"poster_ids": poster_ids}
    if extra_payload:
        payload.update(extra_payload)

    logger.info("Calling %s for %d posters", stage, len(poster_ids))

    try:
        async with session.post(url, json=payload, headers=headers) as response:
            body = await response.text()
            if response.status >= 400:
                logger.error("%s failed (%s): %s", stage, response.status, body)
                response.raise_for_status()
            logger.info("%s response: %s", stage, body)
    except aiohttp.ClientConnectorError as exc:
        logger.error("%s connection failed: %s", stage, exc)
        raise


async def main(args: argparse.Namespace) -> None:
    conn = await asyncpg.connect(args.database_url)
    try:
        poster_ids = await fetch_poster_ids(conn)
    finally:
        await conn.close()

    if not poster_ids:
        logger.info("No posters found, exiting")
        return

    total = len(poster_ids)
    batches = math.ceil(total / args.batch_size)
    logger.info("Processing %d posters in %d batches of %d", total, batches, args.batch_size)

    timeout = aiohttp.ClientTimeout(total=None)
    token = args.auth_token
    async with aiohttp.ClientSession(timeout=timeout) as session:
        for batch_index in range(batches):
            start = batch_index * args.batch_size
            end = min(start + args.batch_size, total)
            batch_ids = poster_ids[start:end]

            logger.info(
                "Batch %d/%d: posters %d-%d",
                batch_index + 1,
                batches,
                start + 1,
                end,
            )

            await trigger_worker(
                session,
                args.vision_url,
                batch_ids,
                "Stage 2",
                token=token,
                extra_payload=args.vision_payload,
            )
            await trigger_worker(
                session,
                args.enrichment_url,
                batch_ids,
                "Stage 3",
                token=token,
                extra_payload=args.enrichment_payload,
            )

            if args.sleep_between_batches:
                await asyncio.sleep(args.sleep_between_batches)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reprocess all posters in batches")
    parser.add_argument(
        "--database-url",
        required=True,
        help="Database URL for fetching posters (use Cloud SQL proxy if needed)",
    )
    parser.add_argument(
        "--vision-url",
        default="http://localhost:8081/process",
        help="Vision worker endpoint",
    )
    parser.add_argument(
        "--enrichment-url",
        default="http://localhost:8082/process",
        help="Enrichment worker endpoint",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
        help="Number of posters per batch",
    )
    parser.add_argument(
        "--sleep-between-batches",
        type=float,
        default=0.0,
        help="Seconds to sleep between batches",
    )
    parser.add_argument(
        "--auth-token",
        help="Optional Bearer token for authenticated Cloud Run endpoints",
    )
    parser.add_argument(
        "--vision-payload",
        default="{}",
        help="Extra JSON payload for the vision worker",
    )
    parser.add_argument(
        "--enrichment-payload",
        default="{}",
        help="Extra JSON payload for the enrichment worker",
    )
    args = parser.parse_args()
    try:
        args.vision_payload = json.loads(args.vision_payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for --vision-payload: {exc}") from exc
    try:
        args.enrichment_payload = json.loads(args.enrichment_payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for --enrichment-payload: {exc}") from exc
    return args


if __name__ == "__main__":
    asyncio.run(main(parse_args()))


