"""Event detail serializers for frontend responses."""

import html
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import asyncpg

from local_pulse.pipeline.enrichment.constants import (
    SOUNDCLOUD_MIN_FOLLOWERS,
    SOUNDCLOUD_MIN_TRACKS,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
)
from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing
from local_pulse.public_runtime.models import Entity, Event, EventDetail, Poster, PosterMedia
from local_pulse.public_runtime.serializers.event_payload_normalizer import (
    normalize_search_blob_pricing,
    normalize_spotify_fields,
)
from local_pulse.public_runtime.utils.json_utils import flatten_url_list, parse_json_field
from local_pulse.public_runtime.utils.search_blob import (
    deduplicate_datetimes_by_date,
    extract_atmosphere_tags,
    extract_participants,
    parse_event_datetime,
    parse_event_datetimes,
    safe_int,
)
from local_pulse.shared.entity_types import EntityType
from local_pulse.shared.settings import settings


@lru_cache(maxsize=1)
def get_local_tz() -> ZoneInfo:
    return ZoneInfo(settings.default_timezone)


UTC_TZ = ZoneInfo("UTC")


def _build_mock_poster(poster_id: str, now: datetime) -> Poster:
    return Poster(
        poster_id=poster_id,
        file_path="/mock/poster.jpg",
        status="compiled",
        poster_text="Mock poster text",
        overall_theme="Music",
        visual_style="Modern",
        atmosphere="Energetic",
        atmosphere_tags=["electronic", "dance"],
        target_audience="Young adults",
        audience_tags=["18+"],
        website_url=None,
        website_source=None,
        user_provided_urls=None,
        ticketing_url=None,
        enriched_at=now,
        uploaded_by=None,
        compiled_pulse_script=None,
    )


def _build_mock_event(poster_id: str, now: datetime) -> Event:
    return Event(
        event_id=poster_id,
        title="Visual Test Event",
        description="This is a mock event for visual testing.",
        schedule=None,
        event_datetime=now + timedelta(days=1),
        event_datetimes=None,
        location="Test Venue, Amsterdam",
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
    now = datetime.now(get_local_tz())
    return EventDetail(
        poster=_build_mock_poster(poster_id, now),
        event=_build_mock_event(poster_id, now),
        performers=[],
        venue=None,
        poster_url="/api/posters/mock-poster.jpg",
        poster_media=[],
    )


def build_event_detail_from_search_blob(
    poster_row: asyncpg.Record,
    entity_rows: list[asyncpg.Record],
    *,
    poster_url: str,
    poster_media: list[PosterMedia] | None = None,
) -> EventDetail | None:
    """
    Build EventDetail object from poster + search_blob + entities.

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

    return _build_event_detail(
        poster=poster,
        event=event,
        entity_rows=entity_rows,
        poster_url=poster_url,
        poster_media=poster_media,
    )


def build_event_detail_from_rows(
    event_row: asyncpg.Record,
    entity_rows: list[asyncpg.Record],
    *,
    poster_url: str,
    poster_media: list[PosterMedia] | None = None,
) -> EventDetail | None:
    """Build EventDetail object from database rows."""
    poster_id = str(event_row["poster_id"])

    poster = _build_poster_from_row(
        event_row,
        poster_id=poster_id,
    )
    event = _build_event_from_rows(event_row)

    return _build_event_detail(
        poster=poster,
        event=event,
        entity_rows=entity_rows,
        poster_url=poster_url,
        poster_media=poster_media,
    )


def _build_event_detail(
    *,
    poster: Poster,
    event: Event,
    entity_rows: list[asyncpg.Record],
    poster_url: str,
    poster_media: list[PosterMedia] | None = None,
) -> EventDetail:
    entities = _build_entities(entity_rows)
    venues, performers = _split_venues_and_performers(entities)

    return EventDetail(
        poster=poster,
        event=event,
        performers=performers,
        venue=venues[0] if venues else None,
        poster_url=poster_url,
        poster_media=poster_media or [],
    )


def _normalize_datetime(value: Any | None) -> datetime | None:
    if not value or not hasattr(value, "tzinfo"):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC_TZ)
    return value.astimezone(get_local_tz())


def _normalize_event_datetimes(value: Any | None) -> list[datetime] | None:
    if not value:
        return None

    converted_datetimes = []
    for dt_value in value:
        if dt_value and hasattr(dt_value, "tzinfo"):
            if dt_value.tzinfo is None:
                dt_value = dt_value.replace(tzinfo=UTC_TZ)
            converted_datetimes.append(dt_value.astimezone(get_local_tz()))
        else:
            converted_datetimes.append(dt_value)

    deduped = deduplicate_datetimes_by_date(converted_datetimes) if converted_datetimes else None
    return sorted(deduped) if deduped else None


def _normalize_spotify_payload(spotify: Any, *, is_venue_or_event: bool) -> dict[str, Any] | None:
    if not isinstance(spotify, dict):
        return None

    normalized = normalize_spotify_fields(spotify)

    spotify_url = normalized.get("url")
    has_url = bool(spotify_url and isinstance(spotify_url, str) and spotify_url.strip())

    top_tracks = normalized["top_tracks"]
    albums = normalized["albums"]
    followers = normalized["followers"]
    popularity = normalized.get("popularity", 0)

    tracks_count = len(top_tracks) if isinstance(top_tracks, list) else 0
    albums_count = len(albums) if isinstance(albums, list) else 0
    followers_int = safe_int(followers, default=0)
    popularity_int = safe_int(popularity, default=0)

    has_tracks = tracks_count > 0
    has_albums = albums_count > 0
    has_sufficient_followers = (
        followers_int >= SPOTIFY_MIN_FOLLOWERS and popularity_int >= SPOTIFY_MIN_POPULARITY
    )
    has_valid_content = has_url or has_tracks or has_albums or has_sufficient_followers

    if not has_valid_content or is_venue_or_event:
        return None

    return normalized


def _normalize_soundcloud_payload(
    soundcloud: Any, *, is_venue_or_event: bool
) -> dict[str, Any] | None:
    if not isinstance(soundcloud, dict):
        return None

    soundcloud_url = soundcloud.get("url")
    has_url = bool(soundcloud_url and isinstance(soundcloud_url, str) and soundcloud_url.strip())

    top_tracks = soundcloud.get("top_tracks", [])
    tracks_count = len(top_tracks) if isinstance(top_tracks, list) else 0

    followers = safe_int(soundcloud.get("followers_count", 0), default=0)
    track_count = safe_int(soundcloud.get("track_count", 0), default=0)

    has_tracks = tracks_count >= SOUNDCLOUD_MIN_TRACKS or track_count >= SOUNDCLOUD_MIN_TRACKS
    has_followers = followers >= SOUNDCLOUD_MIN_FOLLOWERS
    has_valid_content = has_url or has_tracks or has_followers

    if not has_valid_content or is_venue_or_event:
        return None

    return soundcloud


def _parse_optional_json_dict(value: Any) -> dict[str, Any] | None:
    parsed = parse_json_field(value)
    if not isinstance(parsed, dict):
        return None
    return parsed


def _is_venue_or_event_entity(entity_type: str) -> bool:
    normalized = entity_type.lower()
    return "venue" in normalized or "event" in normalized


def _performer_detail_score(entity: Entity) -> float:
    return float(
        sum(
            (
                1 if entity.description else 0,
                1 if entity.social_media else 0,
                1 if entity.spotify else 0,
                1 if entity.google_kg else 0,
            )
        )
        + (entity.confidence or 0)
    )


def _build_entity(row: asyncpg.Record) -> Entity:
    social_media = _parse_optional_json_dict(row.get("social_media_text"))
    google_places = _parse_optional_json_dict(row.get("google_places_text"))
    google_kg = _parse_optional_json_dict(row.get("google_kg_text"))

    entity_type = row["entity_type"]
    is_venue_or_event = _is_venue_or_event_entity(entity_type)

    spotify = _normalize_spotify_payload(
        _parse_optional_json_dict(row.get("spotify_text")),
        is_venue_or_event=is_venue_or_event,
    )
    soundcloud = _normalize_soundcloud_payload(
        _parse_optional_json_dict(row.get("soundcloud_text")),
        is_venue_or_event=is_venue_or_event,
    )

    urls_raw = row.get("urls")
    urls = parse_json_field(urls_raw) if urls_raw is not None else None
    if urls is not None and not isinstance(urls, list):
        urls = None

    return Entity(
        entity_id=str(row["entity_id"]),
        name=row["name"],
        entity_type=entity_type,
        confidence=row.get("confidence"),
        is_musical=row.get("is_musical", False),
        description=row.get("description"),
        event_role=row.get("event_role"),
        social_media=social_media,
        google_places=google_places,
        spotify=spotify,
        soundcloud=soundcloud,
        google_kg=google_kg,
        enriched_at=row.get("enriched_at"),
        urls=urls,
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

    atmosphere_tags = row.get("atmosphere_tags")
    ticketing_url = row.get("ticketing_url")

    if search_blob is not None:
        atmosphere_tags = extract_atmosphere_tags(search_blob) or atmosphere_tags
        ticketing_url = ticketing_url or search_blob.get("ticketing_url")

    return Poster(
        poster_id=poster_id,
        file_path=row["file_path"],
        status=row["status"],
        poster_text=row.get("poster_text"),
        overall_theme=row.get("overall_theme"),
        visual_style=row.get("visual_style"),
        atmosphere=row.get("atmosphere"),
        atmosphere_tags=atmosphere_tags,
        target_audience=row.get("target_audience"),
        audience_tags=row.get("audience_tags"),
        website_url=row.get("website_url"),
        website_source=row.get("website_source"),
        user_provided_urls=user_provided_urls,
        ticketing_url=ticketing_url,
        enriched_at=row.get("enriched_at"),
        uploaded_by=row.get("uploaded_by"),
        compiled_pulse_script=row.get("compiled_pulse_script"),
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

    raw_title = search_blob.get("title") or "Event"
    title = html.unescape(str(raw_title))

    # Read structured enrichment fields from the joined event row (if available)
    embed_urls_raw = row.get("event_embed_urls") if row is not None else None
    embed_urls = parse_json_field(embed_urls_raw) if embed_urls_raw is not None else None
    if embed_urls is not None and not isinstance(embed_urls, list):
        embed_urls = None

    return Event(
        event_id=poster_id,
        title=title,
        description=(row.get("event_description") if row is not None else None)
        or search_blob.get("description"),
        schedule=None,
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        location=search_blob.get("venue_address"),
        performers=extract_participants(search_blob),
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
        description_paragraphs=row.get("description_paragraphs") if row is not None else None,
        genre_tags=row.get("genre_tags") if row is not None else None,
        vibe_tags=row.get("vibe_tags") if row is not None else None,
        type_tags=row.get("type_tags") if row is not None else None,
        lineup_text=row.get("lineup_text") if row is not None else None,
        embed_urls=embed_urls,
    )


def _build_event_from_rows(event_row: asyncpg.Record) -> Event:
    pricing_value = parse_json_field(event_row.get("pricing"))

    if event_row.get("event_id") is not None and event_row.get("title") is not None:
        event_datetime = _normalize_datetime(event_row.get("event_datetime"))
        event_datetimes = _normalize_event_datetimes(
            event_row.get("all_event_datetimes") or event_row.get("event_datetimes")
        )
        title = html.unescape(str(event_row["title"]))

        embed_urls_raw = event_row.get("embed_urls")
        embed_urls = parse_json_field(embed_urls_raw) if embed_urls_raw is not None else None
        if embed_urls is not None and not isinstance(embed_urls, list):
            embed_urls = None

        return Event(
            event_id=str(event_row["event_id"]),
            title=title,
            description=event_row.get("description"),
            schedule=event_row.get("schedule"),
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            location=event_row.get("location"),
            performers=event_row.get("performers"),
            pricing=pricing_value,
            event_page_url=event_row.get("event_page_url"),
            is_recurring=event_row.get("is_recurring", False),
            recurrence_pattern=event_row.get("recurrence_pattern"),
            is_multi_day=event_row.get("is_multi_day", False),
            is_series_instance=event_row.get("is_series_instance", False),
            series_name=event_row.get("series_name"),
            is_cancelled=event_row.get("is_cancelled", False),
            is_sold_out=event_row.get("is_sold_out", False),
            is_postponed=event_row.get("is_postponed", False),
            description_paragraphs=event_row.get("description_paragraphs"),
            genre_tags=event_row.get("genre_tags"),
            vibe_tags=event_row.get("vibe_tags"),
            type_tags=event_row.get("type_tags"),
            lineup_text=event_row.get("lineup_text"),
            embed_urls=embed_urls,
        )

    return Event(
        event_id="placeholder",
        title="Event Information Pending",
        description="Event details are being processed.",
        schedule=None,
        event_datetime=None,
        event_datetimes=None,
        location=None,
        performers=None,
        pricing=None,
        event_page_url=None,
    )


def _build_entities(entity_rows: list[asyncpg.Record]) -> list[Entity]:
    return [_build_entity(row) for row in entity_rows]


def _split_venues_and_performers(
    entities: list[Entity],
) -> tuple[list[Entity], list[Entity]]:
    venues = [entity for entity in entities if EntityType.normalize(entity.entity_type).is_venue]
    performers_raw = [
        entity
        for entity in entities
        if not EntityType.normalize(entity.entity_type).is_venue
        and entity.entity_type.lower() != "event"
    ]

    seen_names: dict[str, Entity] = {}
    performers: list[Entity] = []
    for performer in performers_raw:
        name_lower = performer.name.lower().strip()
        if name_lower in seen_names:
            existing = seen_names[name_lower]
            existing_score = _performer_detail_score(existing)
            new_score = _performer_detail_score(performer)
            if new_score > existing_score:
                idx = performers.index(existing)
                performers[idx] = performer
                seen_names[name_lower] = performer
        else:
            seen_names[name_lower] = performer
            performers.append(performer)

    return venues, performers


__all__ = [
    "build_mock_event_detail",
    "build_event_detail_from_search_blob",
    "build_event_detail_from_rows",
]
