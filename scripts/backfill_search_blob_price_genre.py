"""Backfill search_blob price + genre fields from compiled Pulse Scripts."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

import asyncpg

from apps.enrichment.compiler.search_blob_extractor import extract_search_blob
from apps.enrichment.utils.pricing_utils import parse_raw_pricing
from apps.frontend.utils.json_utils import parse_json_field
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

BATCH_SIZE = 200
POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 4


def build_price_json(raw_price: Any) -> str | None:
    normalized = parse_raw_pricing(raw_price)
    if not normalized:
        return None

    normalized = dict(normalized)

    if normalized.get("free") is True and not any(
        key in normalized for key in ("amount", "min", "max")
    ):
        normalized["amount"] = 0

    if any(key in normalized for key in ("amount", "min", "max")) and "currency" not in normalized:
        normalized["currency"] = settings.default_currency
    if isinstance(normalized.get("currency"), str) and normalized["currency"]:
        normalized["currency"] = normalized["currency"].upper()

    payload = {
        key: normalized[key]
        for key in ("free", "amount", "min", "max", "currency", "details")
        if key in normalized
    }
    if not payload:
        return None

    return json.dumps(payload, separators=(",", ":"))


def normalize_genre_tags(value: Any) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()

    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = value
    else:
        return []

    for raw in values:
        if not isinstance(raw, str):
            continue
        tag = raw.strip().lower()
        if tag and tag not in seen:
            tags.append(tag)
            seen.add(tag)

    return tags


async def fetch_batch(
    conn: asyncpg.Connection,
    last_id: str | None,
    batch_size: int,
) -> list[asyncpg.Record]:
    query = """
        SELECT poster_id, compiled_pulse_script, search_blob, region
        FROM posters
        WHERE compiled_pulse_script IS NOT NULL
            AND search_blob IS NOT NULL
            AND ($1::uuid IS NULL OR poster_id > $1)
        ORDER BY poster_id
        LIMIT $2
    """
    return await conn.fetch(query, last_id, batch_size)


async def run_backfill() -> None:
    if not settings.database_url:
        raise ValueError("SUPABASE_DATABASE_URL not configured")

    pool = await asyncpg.create_pool(
        settings.database_url,
        min_size=POOL_MIN_SIZE,
        max_size=POOL_MAX_SIZE,
    )
    updated = 0
    scanned = 0
    last_id: str | None = None

    try:
        async with pool.acquire() as conn:
            while True:
                rows = await fetch_batch(conn, last_id, BATCH_SIZE)
                if not rows:
                    break

                for row in rows:
                    poster_id = str(row["poster_id"])
                    last_id = poster_id
                    scanned += 1

                    search_blob = parse_json_field(row.get("search_blob"))
                    if not isinstance(search_blob, dict):
                        continue

                    pulse_script = row.get("compiled_pulse_script")
                    if not isinstance(pulse_script, str) or not pulse_script.strip():
                        continue

                    extracted = extract_search_blob(
                        pulse_script, region=row.get("region")
                    )

                    original_genres = normalize_genre_tags(search_blob.get("genre_tags"))
                    extracted_genres = normalize_genre_tags(extracted.get("genre_tags"))
                    if not extracted_genres:
                        extracted_genres = normalize_genre_tags(
                            extracted.get("event_type") or extracted.get("type_tags")
                        )
                    if not extracted_genres:
                        extracted_genres = normalize_genre_tags(
                            search_blob.get("event_type") or search_blob.get("type_tags")
                        )
                    if not original_genres and extracted_genres:
                        search_blob["genre_tags"] = extracted_genres

                    raw_price = search_blob.get("price") or extracted.get("price")
                    price_json = build_price_json(raw_price)
                    if price_json:
                        search_blob["price"] = price_json

                    if price_json or (not original_genres and extracted_genres):
                        await conn.execute(
                            """
                            UPDATE posters
                            SET search_blob = $1::jsonb, updated_at = NOW()
                            WHERE poster_id = $2
                            """,
                            json.dumps(search_blob),
                            poster_id,
                        )
                        updated += 1

        logger.info("Backfill complete: scanned=%s updated=%s", scanned, updated)
    finally:
        await pool.close()


def main() -> None:
    asyncio.run(run_backfill())


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
