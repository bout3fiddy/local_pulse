"""Search orchestration service.

Owns the full hybrid search flow: filter building, embedding
computation, and repository dispatch.  BM25 (weighted tsvector),
trigram fuzzy matching, and vector semantic search handle all query
understanding — no intent extraction or query decomposition needed.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone as datetime_timezone
from typing import TYPE_CHECKING

import asyncpg

from local_pulse.public_runtime.utils.time_window import (
    TimeIntent,
    compute_time_window,
    resolve_timezone_name,
)

if TYPE_CHECKING:
    from local_pulse.public_runtime.repositories.event_query_repository import (
        EventQueryRepository,
    )

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EventQueryFilterSpec:
    city: str | None = None
    event_type: str | None = None
    venue: str | None = None
    genre_tags: list[str] | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    weekend_only: bool = False
    weekend_timezone: str | None = None

    def has_structured_filters(self) -> bool:
        has_window = self.window_start is not None and self.window_end is not None
        return bool(
            self.city
            or self.event_type
            or self.venue
            or self.genre_tags
            or has_window
            or self.weekend_only
        )


def _normalize_filter_value(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower()
    return normalized or None


def _normalize_filter_tags(values: str | tuple[str, ...] | None) -> list[str] | None:
    if values is None:
        return None
    source_values = values.split(",") if isinstance(values, str) else list(values)
    normalized = [value.strip().lower() for value in source_values if value and value.strip()]
    return normalized or None


def _derive_time_filters(
    *,
    time_intent: TimeIntent | None,
    timezone: str | None,
) -> tuple[datetime | None, datetime | None, bool, str | None]:
    if time_intent == "upcoming":
        return datetime.now(datetime_timezone.utc), None, False, None
    if time_intent == "weekend":
        return datetime.now(datetime_timezone.utc), None, True, resolve_timezone_name(timezone)
    if time_intent:
        window = compute_time_window(time_intent, timezone_name=timezone)
        return window.start_utc, window.end_utc, False, None
    return None, None, False, None


def build_event_query_filter_spec(
    *,
    city: str | None = None,
    event_type: str | None = None,
    venue: str | None = None,
    genre: str | tuple[str, ...] | None = None,
    time_intent: TimeIntent | None = None,
    timezone: str | None = None,
) -> EventQueryFilterSpec:
    """Build query filters from API-provided parameters only.

    Genre/event_type filters are only applied when explicitly provided
    by the API caller (e.g., frontend dropdown).  They are NOT extracted
    from the search query text — BM25 and vector search handle that.
    """
    window_start, window_end, weekend_only, weekend_timezone = _derive_time_filters(
        time_intent=time_intent,
        timezone=timezone,
    )
    return EventQueryFilterSpec(
        city=_normalize_filter_value(city),
        event_type=_normalize_filter_value(event_type),
        venue=_normalize_filter_value(venue),
        genre_tags=_normalize_filter_tags(genre),
        window_start=window_start,
        window_end=window_end,
        weekend_only=weekend_only,
        weekend_timezone=weekend_timezone,
    )


async def _compute_query_embedding(text: str) -> list[float] | None:
    try:
        from local_pulse.shared.embedding_service import (
            EmbeddingBackendUnavailableError,
            aencode_text,
        )

        return await aencode_text(text)
    except EmbeddingBackendUnavailableError as exc:
        logger.debug("Query embedding unavailable, falling back to BM25-only: %s", exc)
        return None
    except Exception:
        logger.warning("Query embedding failed, falling back to BM25-only", exc_info=True)
        return None


class SearchService:
    """Orchestrates hybrid search: BM25 + trigram + vector, fused with RRF."""

    def __init__(self, event_queries: EventQueryRepository) -> None:
        self._event_queries = event_queries

    async def search_rows(
        self,
        query: str,
        limit: int,
        *,
        time_intent: TimeIntent | None = None,
        city: str | None = None,
        timezone: str | None = None,
    ) -> list[asyncpg.Record]:
        """Run the full search pipeline and return raw DB rows."""
        raw_query = query.strip() if query else ""
        if not raw_query and not time_intent and not (city and city.strip()):
            return []

        filters = build_event_query_filter_spec(
            city=city,
            time_intent=time_intent,
            timezone=timezone,
        )

        if raw_query:
            query_embedding = await _compute_query_embedding(raw_query)
            return await self._event_queries.fetch_search_rows(
                raw_query,
                limit,
                city=filters.city,
                venue=filters.venue,
                event_type=filters.event_type,
                genre_tags=filters.genre_tags,
                window_start=filters.window_start,
                window_end=filters.window_end,
                weekend_only=filters.weekend_only,
                weekend_timezone=filters.weekend_timezone,
                query_embedding=query_embedding,
            )
        elif filters.has_structured_filters():
            return await self._event_queries.fetch_event_rows(
                limit=limit,
                offset=0,
                city=filters.city,
                event_type=filters.event_type,
                venue=filters.venue,
                genre_tags=filters.genre_tags,
                window_start=filters.window_start,
                window_end=filters.window_end,
                weekend_only=filters.weekend_only,
                weekend_timezone=filters.weekend_timezone,
            )
        else:
            return []
