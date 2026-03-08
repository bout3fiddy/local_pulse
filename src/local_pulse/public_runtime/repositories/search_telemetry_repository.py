"""Repository for search telemetry persistence."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)

SEARCH_TELEMETRY_QUERY_FIELDS: tuple[str, ...] = (
    "event_name",
    "route",
    "anon_id",
    "query",
    "results_count",
    "status",
    "error_message",
    "timezone",
    "device_type",
    "browser",
    "language",
    "ip_region",
    "referrer",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "event_properties_json",
)

EXTENDED_TELEMETRY_QUERY = """
    INSERT INTO search_telemetry (
        event_name,
        route,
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
    )
    VALUES (
        $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
        $14, $15, $16, $17, $18, $19::jsonb
    )
"""


def _serialize_event_properties(value: Any) -> str | None:
    if not value:
        return None
    return json.dumps(value)


@dataclass(frozen=True)
class SearchTelemetryPayload:
    event_name: str | None
    route: str | None
    anon_id: str | None
    query: str | None
    results_count: int | None
    status: str | None
    error_message: str | None
    timezone: str | None
    device_type: str | None
    browser: str | None
    language: str | None
    ip_region: str | None
    referrer: str | None
    utm_source: str | None
    utm_medium: str | None
    utm_campaign: str | None
    utm_term: str | None
    utm_content: str | None
    event_properties_json: str | None

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> SearchTelemetryPayload:
        return cls(
            event_name=payload.get("event_name"),
            route=payload.get("route"),
            anon_id=payload.get("anon_id"),
            query=payload.get("query"),
            results_count=payload.get("results_count"),
            status=payload.get("status"),
            error_message=payload.get("error_message"),
            timezone=payload.get("timezone"),
            device_type=payload.get("device_type"),
            browser=payload.get("browser"),
            language=payload.get("language"),
            ip_region=payload.get("ip_region"),
            referrer=payload.get("referrer"),
            utm_source=payload.get("utm_source"),
            utm_medium=payload.get("utm_medium"),
            utm_campaign=payload.get("utm_campaign"),
            utm_term=payload.get("utm_term"),
            utm_content=payload.get("utm_content"),
            event_properties_json=_serialize_event_properties(payload.get("event_properties")),
        )

    def to_query_args(self) -> tuple[Any, ...]:
        return tuple(getattr(self, field_name) for field_name in SEARCH_TELEMETRY_QUERY_FIELDS)


class SearchTelemetryRepository:
    """Database operations for search telemetry."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert_telemetry(
        self,
        payload: dict[str, Any],
    ) -> None:
        telemetry_payload = SearchTelemetryPayload.from_mapping(payload)

        async with self._pool.acquire() as conn:
            try:
                await conn.execute(
                    EXTENDED_TELEMETRY_QUERY,
                    *telemetry_payload.to_query_args(),
                )
            except asyncpg.UndefinedColumnError as exc:
                logger.error(
                    "search_telemetry extended schema is required; queue-worker startup migrations must complete before writing telemetry",
                    exc_info=True,
                )
                raise RuntimeError(
                    "search_telemetry extended schema unavailable; deploy queue-worker so startup migrations can run"
                ) from exc

    async def delete_by_anon_id(self, anon_id: str) -> None:
        """Delete telemetry rows by anonymous id."""
        query = "DELETE FROM search_telemetry WHERE anon_id = $1"
        async with self._pool.acquire() as conn:
            await conn.execute(query, anon_id)
