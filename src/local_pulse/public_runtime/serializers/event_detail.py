"""Event detail serializers for frontend responses."""

import html
from datetime import datetime
from typing import Any

import asyncpg

from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing
from local_pulse.public_runtime.models import Entity, Event, EventDetail, Poster, PosterMedia
from local_pulse.public_runtime.serializers.event_payload_normalizer import (
    normalize_search_blob_pricing,
)
from local_pulse.public_runtime.utils.json_utils import flatten_url_list, parse_json_field
from local_pulse.public_runtime.utils.search_blob import (
    extract_participants,
    extract_tags,
    get_default_tz,
    parse_event_datetime,
    parse_event_datetimes,
)


def _unescape(val: Any) -> str | None:
    return html.unescape(val) if isinstance(val, str) else val


def _unescape_list(vals: list[str] | None) -> list[str] | None:
    if not vals:
        return vals
    return [html.unescape(v) for v in vals]


def _build_mock_poster(poster_id: str, now: datetime) -> Poster:
    return Poster(
        poster_id=poster_id,
        file_path="/mock/poster.jpg",
        status="compiled",
        poster_text="Mock poster text",
        visual_style="Modern",
        atmosphere="Energetic",
        tags=["electronic", "dance"],
        target_audience="Young adults",
        audience_tags=["18+"],
        website_url=None,
        website_source=None,
        user_provided_urls=None,
        ticketing_url=None,
        enriched_at=now,
        uploaded_by=None,
    )


def _build_mock_event(poster_id: str, now: datetime) -> Event:
    return Event(
        event_id=poster_id,
        title="Visual Test Event",
        description="This is a mock event for visual testing.",
        schedule=None,
        event_datetime=now,
        event_datetimes=None,
        performers=["Test Artist 1", "Test Artist 2"],
        pricing={"details": "€10"},
        event_page_url=None,
        is_recurring=False,
        recurrence_pattern=None,
        is_multi_day=False,
        is_series_instance=False,
        series_name=None,
        is_cancelled=False,
        is_sold_out=False,
        is_postponed=False,
    )


def build_mock_event_detail(poster_id: str) -> EventDetail:
    """Return mock event detail for visual testing."""
    now = datetime.now(get_default_tz())
    return EventDetail(
        poster=_build_mock_poster(poster_id, now),
        event=_build_mock_event(poster_id, now),
        poster_url="/api/posters/mock-poster.jpg",
        poster_media=[],
    )


def _build_entity(row: asyncpg.Record) -> Entity:
    links_raw = parse_json_field(row.get("links"))
    links = links_raw if isinstance(links_raw, list) else None
    return Entity(
        entity_id=row["entity_id"],
        name=row["name"],
        entity_type=row["entity_type"],
        description=row.get("description"),
        event_role=row.get("event_role"),
        links=links or None,
    )


def _build_entities(rows: list[asyncpg.Record]) -> list[Entity]:
    return [_build_entity(r) for r in rows]


def build_event_detail_from_search_blob(
    poster_row: asyncpg.Record,
    *,
    poster_url: str,
    poster_media: list[PosterMedia] | None = None,
    entity_rows: list[asyncpg.Record] | None = None,
) -> EventDetail | None:
    """
    Build EventDetail object from poster + search_blob.

    Uses search_blob JSONB for event data instead of JOINing with events table.
    """
    poster_id = str(poster_row["poster_id"])

    search_blob = _normalize_search_blob(poster_row)
    poster = _build_poster_from_row(
        poster_row,
        poster_id=poster_id,
        search_blob=search_blob,
    )
    event = _build_event_from_search_blob(search_blob, poster_id=poster_id, row=poster_row)

    return EventDetail(
        poster=poster,
        event=event,
        poster_url=poster_url,
        poster_media=poster_media or [],
        entities=_build_entities(entity_rows or []),
        venue_name=_unescape(search_blob.get("venue_name")),
        venue_city=_unescape(search_blob.get("venue_city")),
        venue_maps_url=search_blob.get("venue_maps_url"),
    )


def _normalize_search_blob(row: asyncpg.Record) -> dict[str, Any]:
    search_blob_raw = row.get("search_blob")
    search_blob = parse_json_field(search_blob_raw)
    if not isinstance(search_blob, dict):
        return {}
    return search_blob


def _build_poster_from_row(
    row: asyncpg.Record,
    *,
    poster_id: str,
    search_blob: dict[str, Any] | None = None,
) -> Poster:
    user_provided_urls = flatten_url_list(row.get("user_provided_urls"))

    tags = row.get("tags")
    ticketing_url = row.get("ticketing_url")

    if search_blob is not None:
        tags = extract_tags(search_blob) or tags
        ticketing_url = ticketing_url or search_blob.get("ticketing_url")

    return Poster(
        poster_id=poster_id,
        file_path=row["file_path"],
        status=row["status"],
        tags=tags,
        user_provided_urls=user_provided_urls,
        ticketing_url=ticketing_url,
        enriched_at=row.get("enriched_at"),
        uploaded_by=row.get("uploaded_by"),
    )


def _build_event_from_search_blob(
    search_blob: dict[str, Any],
    *,
    poster_id: str,
    row: Any = None,
) -> Event:
    event_datetime = parse_event_datetime(search_blob)
    event_datetimes = parse_event_datetimes(search_blob)

    pricing_value = None
    raw_price = normalize_search_blob_pricing(search_blob)
    if raw_price is not None:
        parsed_pricing = parse_raw_pricing(raw_price)
        pricing_value = parsed_pricing if parsed_pricing else None

    # Prefer structured pricing column from joined events row (asyncpg
    # returns JSONB as native dict, so no parse_json_field needed).
    if row is not None:
        event_pricing_raw = row.get("event_pricing")
        if isinstance(event_pricing_raw, dict):
            pricing_value = event_pricing_raw

    raw_title = search_blob.get("title") or "Event"
    title = html.unescape(str(raw_title))

    raw_desc = (row.get("event_description") if row is not None else None) or search_blob.get(
        "description"
    )

    # Read structured enrichment fields from the joined event row (if available)
    embed_urls_raw = row.get("event_embed_urls") if row is not None else None
    embed_urls = parse_json_field(embed_urls_raw) if embed_urls_raw is not None else None
    if embed_urls is not None and not isinstance(embed_urls, list):
        embed_urls = None

    # Canonical event_datetime_ranges from the events row (JSONB). event_datetime /
    # event_datetimes above are derived projections and lose stop times.
    event_datetime_ranges = None
    if row is not None:
        ranges_raw = row.get("event_datetime_ranges")
        parsed_ranges = parse_json_field(ranges_raw) if ranges_raw is not None else None
        if isinstance(parsed_ranges, list):
            event_datetime_ranges = parsed_ranges

    return Event(
        event_id=poster_id,
        title=title,
        description=_unescape(raw_desc),
        schedule=None,
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        event_datetime_ranges=event_datetime_ranges,
        performers=_unescape_list(extract_participants(search_blob)),
        pricing=pricing_value,
        event_page_url=None,
        is_recurring=search_blob.get("is_recurring", False),
        recurrence_pattern=search_blob.get("recurrence_pattern"),
        is_multi_day=search_blob.get("is_multi_day", False),
        is_series_instance=False,
        series_name=None,
        is_cancelled=search_blob.get("is_cancelled", False),
        is_sold_out=search_blob.get("is_sold_out", False),
        is_postponed=search_blob.get("is_postponed", False),
        event_type=_unescape(search_blob.get("event_type")),
        description_paragraphs=row.get("description_paragraphs") if row is not None else None,
        tags=row.get("tags") if row is not None else None,
        lineup_text=row.get("lineup_text") if row is not None else None,
        embed_urls=embed_urls,
    )


__all__ = [
    "build_mock_event_detail",
    "build_event_detail_from_search_blob",
]
