"""Seed local telemetry data for the admin analytics dashboard."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import random
import uuid
from typing import Any

from local_pulse.shared.database import DatabasePool
from local_pulse.shared.settings import settings

SEARCH_QUERIES = [
    "techno",
    "house",
    "disco",
    "garage",
    "ambient",
    "festival",
    "open air",
    "live jazz",
    "club night",
    "warehouse party",
]
POSTER_IDS = ["poster_a", "poster_b", "poster_c", "poster_d", "poster_e"]
UPLOAD_SOURCES = ["web", "drag_drop", "camera"]
AUTH_PROVIDERS = ["google", "github"]
BROWSERS = ["chrome", "safari", "firefox"]
DEVICE_TYPES = ["desktop", "mobile"]
LANGUAGES = ["en-US", "nl-NL", "en-GB"]
UTM_SOURCES = ["newsletter", "instagram", "google"]
UTM_MEDIUMS = ["email", "social", "cpc"]
UTM_CAMPAIGNS = ["winter", "spring", "launch"]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Seed local telemetry data")
    parser.add_argument("--days", type=int, default=30, help="Number of days to seed")
    parser.add_argument("--users", type=int, default=60, help="Number of anonymous users")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument(
        "--active-rate",
        type=float,
        default=0.28,
        help="Chance a user is active on a given day (0-1)",
    )
    return parser


def _random_time(rng: random.Random, day: dt.date) -> dt.datetime:
    seconds = rng.randint(0, 86_399)
    return dt.datetime.combine(day, dt.time.min, tzinfo=dt.timezone.utc) + dt.timedelta(
        seconds=seconds
    )


def _event_row(
    *,
    created_at: dt.datetime,
    event_name: str,
    anon_id: str,
    route: str,
    query: str,
    results_count: int,
    status: str,
    error_message: str | None,
    timezone: str,
    device_type: str,
    browser: str,
    language: str,
    ip_region: str,
    referrer: str | None,
    utm_source: str | None,
    utm_medium: str | None,
    utm_campaign: str | None,
    utm_term: str | None,
    utm_content: str | None,
    event_properties: dict[str, Any] | None,
) -> tuple[Any, ...]:
    return (
        created_at,
        event_name,
        route,
        None,
        anon_id,
        query,
        results_count,
        status,
        error_message,
        timezone,
        device_type,
        browser,
        language,
        ip_region,
        referrer,
        utm_source,
        utm_medium,
        utm_campaign,
        utm_term,
        utm_content,
        json.dumps(event_properties) if event_properties is not None else None,
    )


def _build_events(days: int, users: int, seed: int, active_rate: float) -> list[tuple[Any, ...]]:
    rng = random.Random(seed)
    anon_ids = [str(uuid.uuid4()) for _ in range(users)]
    today = dt.datetime.now(dt.timezone.utc).date()
    days_list = [today - dt.timedelta(days=offset) for offset in range(days)]

    rows: list[tuple[Any, ...]] = []
    for day in days_list:
        for anon_id in anon_ids:
            if rng.random() > active_rate:
                continue

            base_timezone = "Europe/Amsterdam"
            device_type = rng.choice(DEVICE_TYPES)
            browser = rng.choice(BROWSERS)
            language = rng.choice(LANGUAGES)
            ip_region = "NH"
            referrer = "https://google.com" if rng.random() < 0.4 else None
            utm_source = rng.choice(UTM_SOURCES) if rng.random() < 0.3 else None
            utm_medium = rng.choice(UTM_MEDIUMS) if utm_source else None
            utm_campaign = rng.choice(UTM_CAMPAIGNS) if utm_source else None

            search_count = rng.randint(1, 3)
            for _ in range(search_count):
                query = rng.choice(SEARCH_QUERIES)
                results_count = rng.randint(0, 20)
                status = "success"
                error_message = None
                if rng.random() < 0.05:
                    status = "error"
                    error_message = "timeout"
                rows.append(
                    _event_row(
                        created_at=_random_time(rng, day),
                        event_name="search_submitted",
                        anon_id=anon_id,
                        route="/search",
                        query=query,
                        results_count=results_count,
                        status=status,
                        error_message=error_message,
                        timezone=base_timezone,
                        device_type=device_type,
                        browser=browser,
                        language=language,
                        ip_region=ip_region,
                        referrer=referrer,
                        utm_source=utm_source,
                        utm_medium=utm_medium,
                        utm_campaign=utm_campaign,
                        utm_term=None,
                        utm_content=None,
                        event_properties=None,
                    )
                )

            if rng.random() < 0.65:
                for _ in range(rng.randint(1, 2)):
                    poster_id = rng.choice(POSTER_IDS)
                    rows.append(
                        _event_row(
                            created_at=_random_time(rng, day),
                            event_name="event_viewed",
                            anon_id=anon_id,
                            route=f"/events/{poster_id}",
                            query="",
                            results_count=0,
                            status="success",
                            error_message=None,
                            timezone=base_timezone,
                            device_type=device_type,
                            browser=browser,
                            language=language,
                            ip_region=ip_region,
                            referrer=referrer,
                            utm_source=utm_source,
                            utm_medium=utm_medium,
                            utm_campaign=utm_campaign,
                            utm_term=None,
                            utm_content=None,
                            event_properties={"poster_id": poster_id},
                        )
                    )

            if rng.random() < 0.3:
                poster_id = rng.choice(POSTER_IDS)
                rows.append(
                    _event_row(
                        created_at=_random_time(rng, day),
                        event_name="event_liked",
                        anon_id=anon_id,
                        route=f"/events/{poster_id}",
                        query="",
                        results_count=0,
                        status="success",
                        error_message=None,
                        timezone=base_timezone,
                        device_type=device_type,
                        browser=browser,
                        language=language,
                        ip_region=ip_region,
                        referrer=referrer,
                        utm_source=utm_source,
                        utm_medium=utm_medium,
                        utm_campaign=utm_campaign,
                        utm_term=None,
                        utm_content=None,
                        event_properties={"poster_id": poster_id},
                    )
                )

            if rng.random() < 0.12:
                rows.append(
                    _event_row(
                        created_at=_random_time(rng, day),
                        event_name="upload_started",
                        anon_id=anon_id,
                        route="/upload",
                        query="",
                        results_count=0,
                        status="success",
                        error_message=None,
                        timezone=base_timezone,
                        device_type=device_type,
                        browser=browser,
                        language=language,
                        ip_region=ip_region,
                        referrer=referrer,
                        utm_source=utm_source,
                        utm_medium=utm_medium,
                        utm_campaign=utm_campaign,
                        utm_term=None,
                        utm_content=None,
                        event_properties={"source": rng.choice(UPLOAD_SOURCES)},
                    )
                )
                if rng.random() < 0.7:
                    rows.append(
                        _event_row(
                            created_at=_random_time(rng, day),
                            event_name="upload_completed",
                            anon_id=anon_id,
                            route="/upload",
                            query="",
                            results_count=0,
                            status="success",
                            error_message=None,
                            timezone=base_timezone,
                            device_type=device_type,
                            browser=browser,
                            language=language,
                            ip_region=ip_region,
                            referrer=referrer,
                            utm_source=utm_source,
                            utm_medium=utm_medium,
                            utm_campaign=utm_campaign,
                            utm_term=None,
                            utm_content=None,
                            event_properties={"poster_id": rng.choice(POSTER_IDS)},
                        )
                    )

            if rng.random() < 0.18:
                provider = rng.choice(AUTH_PROVIDERS)
                rows.append(
                    _event_row(
                        created_at=_random_time(rng, day),
                        event_name="auth_started",
                        anon_id=anon_id,
                        route="/auth",
                        query="",
                        results_count=0,
                        status="success",
                        error_message=None,
                        timezone=base_timezone,
                        device_type=device_type,
                        browser=browser,
                        language=language,
                        ip_region=ip_region,
                        referrer=referrer,
                        utm_source=utm_source,
                        utm_medium=utm_medium,
                        utm_campaign=utm_campaign,
                        utm_term=None,
                        utm_content=None,
                        event_properties={"provider": provider},
                    )
                )
                if rng.random() < 0.8:
                    rows.append(
                        _event_row(
                            created_at=_random_time(rng, day),
                            event_name="auth_completed",
                            anon_id=anon_id,
                            route="/auth",
                            query="",
                            results_count=0,
                            status="success",
                            error_message=None,
                            timezone=base_timezone,
                            device_type=device_type,
                            browser=browser,
                            language=language,
                            ip_region=ip_region,
                            referrer=referrer,
                            utm_source=utm_source,
                            utm_medium=utm_medium,
                            utm_campaign=utm_campaign,
                            utm_term=None,
                            utm_content=None,
                            event_properties={"provider": provider},
                        )
                    )

    return rows


async def _run(days: int, users: int, seed: int, active_rate: float) -> None:
    if not settings.supabase_database_url:
        raise RuntimeError("SUPABASE_DATABASE_URL not configured")

    pool_manager = DatabasePool(
        database_url=settings.supabase_database_url,
        min_size=1,
        max_size=5,
        command_timeout=60,
        application_name="telemetry_seed_job",
    )
    await pool_manager.initialize()
    rows = _build_events(days, users, seed, active_rate)

    query = """
        INSERT INTO search_telemetry (
            created_at,
            event_name,
            route,
            user_id,
            anon_id,
            query,
            results_count,
            status,
            error_message,
            timezone,
            device_type,
            browser,
            language,
            ip_region,
            referrer,
            utm_source,
            utm_medium,
            utm_campaign,
            utm_term,
            utm_content,
            event_properties
        ) VALUES (
            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
            $11, $12, $13, $14, $15, $16, $17, $18,
            $19, $20, $21
        )
    """

    async with pool_manager.pool.acquire() as conn:
        await conn.executemany(query, rows)

    await pool_manager.close()
    print(f"seeded_rows {len(rows)}")


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    asyncio.run(_run(args.days, args.users, args.seed, args.active_rate))


if __name__ == "__main__":
    main()
