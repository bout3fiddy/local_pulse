"""Search orchestration service.

Owns the full search flow: intent extraction, filter building,
embedding computation, and repository dispatch.  Extracted from
``database.py`` so search-specific logic has a single home.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone as datetime_timezone
from typing import TYPE_CHECKING

import asyncpg

from local_pulse.public_runtime.services.search_plan_service import (
    SearchPlan,
    extract_search_plan,
)
from local_pulse.public_runtime.utils.time_window import (
    TimeIntent,
    compute_time_window,
    resolve_timezone_name,
)

if TYPE_CHECKING:
    from local_pulse.public_runtime.repositories.event_query_repository import (
        EventQueryRepository,
    )
    from local_pulse.public_runtime.services.search_dictionary_service import (
        SearchDictionaryService,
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
    plan: SearchPlan | None = None,
) -> EventQueryFilterSpec:
    normalized_city = _normalize_filter_value(city)
    if normalized_city is None and plan and plan.filters.city:
        normalized_city = _normalize_filter_value(plan.filters.city)

    normalized_venue = _normalize_filter_value(venue)
    if normalized_venue is None and plan and plan.filters.venue:
        normalized_venue = _normalize_filter_value(plan.filters.venue)

    normalized_event_type = _normalize_filter_value(event_type)
    if normalized_event_type is None and plan and plan.filters.event_type:
        normalized_event_type = _normalize_filter_value(plan.filters.event_type)

    genre_tags = _normalize_filter_tags(genre)
    if genre_tags is None and plan and plan.filters.genre_tags:
        genre_tags = _normalize_filter_tags(plan.filters.genre_tags)

    window_start, window_end, weekend_only, weekend_timezone = _derive_time_filters(
        time_intent=time_intent,
        timezone=timezone,
    )
    return EventQueryFilterSpec(
        city=normalized_city,
        event_type=normalized_event_type,
        venue=normalized_venue,
        genre_tags=genre_tags,
        window_start=window_start,
        window_end=window_end,
        weekend_only=weekend_only,
        weekend_timezone=weekend_timezone,
    )


async def _compute_query_embedding(text: str) -> list[float] | None:
    try:
        from local_pulse.shared.embedding_service import aencode_text

        return await aencode_text(text)
    except Exception:
        logger.warning("Query embedding failed, falling back to BM25-only", exc_info=True)
        return None


class SearchService:
    """Orchestrates hybrid search: intent extraction → filter building → embedding → repository."""

    def __init__(
        self,
        event_queries: EventQueryRepository,
        search_dictionary_service: SearchDictionaryService,
    ) -> None:
        self._event_queries = event_queries
        self._search_dictionary_service = search_dictionary_service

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

        plan = None
        if raw_query:
            dictionary = await self._search_dictionary_service.get_dictionary()
            plan = extract_search_plan(raw_query, dictionary) if not dictionary.is_empty() else None

        filters = build_event_query_filter_spec(
            city=city,
            time_intent=time_intent,
            timezone=timezone,
            plan=plan,
        )

        residual_query = plan.residual_query.strip() if plan else raw_query

        # Vector embedding uses the full raw query — the model understands
        # location/genre context natively ("muziek amsterdam" embeds
        # differently from just "muziek").  BM25 uses the residual after
        # intent extraction strips known city/venue/genre tokens.
        query_embedding = await _compute_query_embedding(raw_query) if raw_query else None

        # Always use the full hybrid search path when the user typed a query.
        # Even when intent extraction consumes the entire query as structured
        # filters (e.g., "food" → genre_tags=["food"]), we still want BM25
        # and vector to run on the raw query — they match events whose
        # genre_tags use synonyms (e.g., "gastronomy" instead of "food").
        if raw_query:
            return await self._event_queries.fetch_search_rows(
                residual_query or raw_query,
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
