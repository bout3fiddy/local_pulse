"""Services for edit routes to keep handlers lean and focused."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from datetime import time as dt_time
from typing import Any, Protocol

import asyncpg
from pydantic import BaseModel

from apps.enrichment.compiler.search_blob_extractor import MarkdownFieldExtractor
from apps.frontend.repositories import EventRepository, PerformerRepository
from apps.frontend.repositories.base import NOT_PROVIDED
from apps.frontend.services.venue_service import lookup_and_update_venue
from apps.frontend.utils.json_utils import parse_json_field
from apps.frontend.validators import validate_datetime, validate_door_time
from apps.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)
MAX_EVENTS_PER_POSTER = 50


class PosterUpdatePayload(Protocol):
    """Protocol for update payloads used by edit services."""

    event_id: str | None
    title: str | None
    description: str | None
    event_datetime: str | None
    door_time: str | None
    pricing: dict[str, Any] | None
    is_cancelled: bool | None
    is_sold_out: bool | None
    is_postponed: bool | None
    venue_name: str | None
    venue_address: str | None
    venue_place_id: str | None
    location: str | None
    ticketing_url: str | None
    event_page_url: str | None
    performers_add: list[dict[str, Any] | str] | None
    performers_remove: list[str] | None
    event_type: str | None
    genres: list[str] | None
    art_styles: list[str] | None


def _coerce_optional_str(value: Any | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return str(value)


def _normalize_performer_payload(
    performer: dict[str, Any] | str | BaseModel,
) -> dict[str, Any] | str:
    if isinstance(performer, BaseModel):
        payload = performer.model_dump(exclude_unset=True)
        return _coerce_performer_urls(payload)
    if isinstance(performer, dict):
        return _coerce_performer_urls(performer)
    return performer


def _coerce_performer_urls(payload: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, value in payload.items():
        if key.endswith("_url") and value is not None:
            normalized[key] = str(value)
        else:
            normalized[key] = value
    return normalized


def validate_update_fields(
    payload: PosterUpdatePayload,
) -> tuple[datetime | object, dt_time | object]:
    """
    Validate and normalize datetime fields for updates.

    @raises ValidationError: When validation fails for provided inputs
    """
    event_datetime_val: datetime | object = NOT_PROVIDED
    door_time_val: dt_time | object = NOT_PROVIDED

    if payload.event_datetime is not None:
        event_datetime_val = validate_datetime(payload.event_datetime)

    if payload.door_time is not None:
        door_time_val = validate_door_time(payload.door_time)

    return event_datetime_val, door_time_val


async def _update_event_fields(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    user_email: str,
    payload: PosterUpdatePayload,
    event_datetime_val: datetime | object,
    door_time_val: dt_time | object,
) -> None:
    await EventRepository.update_event(
        conn=conn,
        poster_id=poster_id,
        user_email=user_email,
        event_id=payload.event_id if payload.event_id is not None else NOT_PROVIDED,
        title=payload.title if payload.title is not None else NOT_PROVIDED,
        description=payload.description if payload.description is not None else NOT_PROVIDED,
        event_datetime=event_datetime_val,
        door_time=door_time_val,
        pricing=payload.pricing if payload.pricing is not None else NOT_PROVIDED,
        is_cancelled=payload.is_cancelled if payload.is_cancelled is not None else NOT_PROVIDED,
        is_sold_out=payload.is_sold_out if payload.is_sold_out is not None else NOT_PROVIDED,
        is_postponed=payload.is_postponed if payload.is_postponed is not None else NOT_PROVIDED,
        location=payload.location if payload.location is not None else NOT_PROVIDED,
        event_page_url=(
            _coerce_optional_str(payload.event_page_url)
            if payload.event_page_url is not None
            else NOT_PROVIDED
        ),
    )


async def _update_poster_fields(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    user_email: str,
    payload: PosterUpdatePayload,
) -> None:
    if payload.ticketing_url is None:
        return
    await EventRepository.update_poster(
        conn=conn,
        poster_id=poster_id,
        user_email=user_email,
        ticketing_url=_coerce_optional_str(payload.ticketing_url),
    )


async def _update_venue_fields(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
) -> None:
    if not (payload.venue_place_id or payload.venue_name or payload.venue_address):
        return

    venue_data = await lookup_and_update_venue(
        conn=conn,
        poster_id=poster_id,
        venue_name=payload.venue_name or "",
        venue_address=payload.venue_address or "",
        place_id=payload.venue_place_id,
    )

    location_value = (
        venue_data.get("address")
        if venue_data and venue_data.get("address")
        else payload.venue_name
    )

    if (venue_data and venue_data.get("address")) or payload.venue_name:
        await _update_event_location(
            conn,
            poster_id,
            payload.event_id,
            location_value,
        )


async def _update_performers(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
) -> None:
    if payload.performers_add:
        normalized = [_normalize_performer_payload(item) for item in payload.performers_add]
        performer_names = await _process_performers_add(conn, poster_id, normalized)
        if performer_names:
            await EventRepository.update_performers_array(
                conn,
                poster_id,
                performer_names,
                action="add",
                event_id=payload.event_id if payload.event_id is not None else NOT_PROVIDED,
            )

    if payload.performers_remove:
        await PerformerRepository.delete_performers(
            conn,
            poster_id,
            payload.performers_remove,
        )
        await EventRepository.update_performers_array(
            conn,
            poster_id,
            payload.performers_remove,
            action="remove",
            event_id=payload.event_id if payload.event_id is not None else NOT_PROVIDED,
        )


async def _update_vision_context_if_needed(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
) -> None:
    if (
        payload.event_type is not None
        or payload.genres is not None
        or payload.art_styles is not None
    ):
        await _update_vision_context(conn, poster_id, payload)


async def apply_update_request(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    user_email: str,
    payload: PosterUpdatePayload,
    event_datetime_val: datetime | object,
    door_time_val: dt_time | object,
) -> None:
    """Apply update request data within an existing transaction."""
    await _update_event_fields(
        conn=conn,
        poster_id=poster_id,
        user_email=user_email,
        payload=payload,
        event_datetime_val=event_datetime_val,
        door_time_val=door_time_val,
    )
    await _update_poster_fields(
        conn=conn,
        poster_id=poster_id,
        user_email=user_email,
        payload=payload,
    )
    await _update_venue_fields(
        conn=conn,
        poster_id=poster_id,
        payload=payload,
    )
    await _update_performers(
        conn=conn,
        poster_id=poster_id,
        payload=payload,
    )
    await _update_vision_context_if_needed(
        conn=conn,
        poster_id=poster_id,
        payload=payload,
    )
    await _sync_search_blob(
        conn=conn,
        poster_id=poster_id,
        payload=payload,
        event_datetime_val=event_datetime_val,
    )


def _normalize_event_id(event_id: str | None) -> int | str | None:
    if event_id is None:
        return None
    if isinstance(event_id, str) and event_id.isdigit():
        return int(event_id)
    return event_id


async def _update_event_location(
    conn: asyncpg.Connection,
    poster_id: str,
    event_id: str | None,
    location_value: str | None,
) -> None:
    normalized_event_id = _normalize_event_id(event_id)
    if normalized_event_id is not None:
        await conn.execute(
            "UPDATE events SET location = $1 WHERE poster_id = $2 AND event_id = $3",
            location_value,
            poster_id,
            normalized_event_id,
        )
    else:
        await conn.execute(
            "UPDATE events SET location = $1 WHERE poster_id = $2",
            location_value,
            poster_id,
        )


async def _process_performers_add(
    conn: asyncpg.Connection,
    poster_id: str,
    performers: list[dict[str, Any] | str | BaseModel],
) -> list[str]:
    """Process performer additions - handles both dict and string formats."""
    performer_names: list[str] = []

    for performer in performers:
        if isinstance(performer, BaseModel):
            performer = _coerce_performer_urls(performer.model_dump(exclude_unset=True))

        if isinstance(performer, dict):
            name = performer.get("name", "").strip()
            if not name:
                continue

            entity_id = performer.get("entity_id")

            if entity_id:
                success = await PerformerRepository.update_performer(
                    conn=conn,
                    entity_id=entity_id,
                    poster_id=poster_id,
                    performer_data=performer,
                    preserve_missing=True,
                )
                if success:
                    performer_names.append(name)
            else:
                try:
                    name = await PerformerRepository.upsert_performer(
                        conn=conn, poster_id=poster_id, performer_data=performer
                    )
                    performer_names.append(name)
                except ValueError as exc:
                    logger.warning("Skipping invalid performer: %s", exc)
                    continue

        elif isinstance(performer, str):
            name = performer.strip()
            if not name:
                continue

            try:
                name = await PerformerRepository.insert_simple_performer(
                    conn=conn, poster_id=poster_id, name=name
                )
                performer_names.append(name)
            except ValueError as exc:
                logger.warning("Skipping invalid performer: %s", exc)
                continue

    return performer_names


async def _update_vision_context(
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
) -> None:
    existing_vc = await conn.fetchrow(
        """
        SELECT vision_context FROM vision_analysis WHERE poster_id = $1
        LIMIT 1
        """,
        poster_id,
    )

    if not existing_vc:
        logger.warning(
            "⚠️  Cannot update vision_context for poster %s: no existing vision_analysis row",
            poster_id,
        )
        return

    vc_raw = existing_vc["vision_context"]
    vc_data = parse_json_field(vc_raw) or {}

    if not isinstance(vc_data, dict):
        logger.warning(
            "vision_context for poster %s is not a dict: %s",
            poster_id,
            type(vc_data),
        )
        vc_data = {}

    if payload.event_type is not None:
        vc_data["event_type"] = payload.event_type if payload.event_type else None
    if payload.genres is not None:
        vc_data["genre_hints"] = payload.genres if payload.genres else []
    if payload.art_styles is not None:
        vc_data["art_style_tags"] = payload.art_styles if payload.art_styles else []

    await conn.execute(
        """
        UPDATE vision_analysis
        SET vision_context = $1::jsonb,
            updated_at = NOW()
        WHERE poster_id = $2
        """,
        json.dumps(vc_data),
        poster_id,
    )

    logger.info("✅ Updated vision_context for poster %s", poster_id)


async def _sync_search_blob(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
    event_datetime_val: datetime | object,
) -> None:
    row = await conn.fetchrow(
        "SELECT search_blob FROM posters WHERE poster_id = $1 LIMIT 1",
        poster_id,
    )
    if not row:
        return

    search_blob = parse_json_field(row.get("search_blob"))
    if not isinstance(search_blob, dict):
        return

    updated_blob = dict(search_blob)
    updated = _apply_search_blob_basic_updates(
        updated_blob=updated_blob,
        payload=payload,
        event_datetime_val=event_datetime_val,
    )
    performers_updated = await _apply_search_blob_performer_updates(
        conn=conn,
        poster_id=poster_id,
        payload=payload,
        updated_blob=updated_blob,
    )
    updated = updated or performers_updated

    if updated:
        updated_blob["full_text"] = _rebuild_full_text(updated_blob)
        await conn.execute(
            """
            UPDATE posters
            SET search_blob = $2::jsonb,
                updated_at = NOW()
            WHERE poster_id = $1
            """,
            poster_id,
            json.dumps(updated_blob),
        )
        logger.info("✅ Updated search_blob for poster %s", poster_id)


def _apply_search_blob_basic_updates(
    *,
    updated_blob: dict[str, Any],
    payload: PosterUpdatePayload,
    event_datetime_val: datetime | object,
) -> bool:
    updated = _apply_search_blob_title_and_datetime(
        updated_blob=updated_blob,
        payload=payload,
        event_datetime_val=event_datetime_val,
    )
    updated = (
        _apply_search_blob_venue(
            updated_blob=updated_blob,
            payload=payload,
        )
        or updated
    )
    updated = (
        _apply_search_blob_taxonomy(
            updated_blob=updated_blob,
            payload=payload,
        )
        or updated
    )
    return updated


def _apply_search_blob_title_and_datetime(
    *,
    updated_blob: dict[str, Any],
    payload: PosterUpdatePayload,
    event_datetime_val: datetime | object,
) -> bool:
    updated = False

    if payload.title is not None:
        updated_blob["title"] = payload.title
        updated = True

    if event_datetime_val is not NOT_PROVIDED and isinstance(event_datetime_val, datetime):
        updated_blob["event_datetime"] = event_datetime_val.isoformat()
        updated_blob["event_datetimes"] = [event_datetime_val.date().isoformat()]
        updated = True

    return updated


def _apply_search_blob_venue(
    *,
    updated_blob: dict[str, Any],
    payload: PosterUpdatePayload,
) -> bool:
    updated = False
    venue_address = None
    if payload.venue_address is not None:
        venue_address = payload.venue_address
    elif payload.location is not None:
        venue_address = payload.location

    if venue_address is not None:
        updated_blob["venue_address"] = venue_address
        extractor = MarkdownFieldExtractor()
        venue_city = extractor.extract_city_from_address(venue_address)
        if venue_city:
            updated_blob["venue_city"] = venue_city
        updated = True

    if payload.venue_name is not None:
        updated_blob["venue_name"] = payload.venue_name
        updated = True

    if payload.venue_place_id is not None:
        updated_blob["venue_place_id"] = payload.venue_place_id
        updated = True
    elif payload.venue_address is not None or payload.location is not None:
        # Address changed without a new place_id; clear stale linkage.
        if "venue_place_id" in updated_blob:
            updated_blob.pop("venue_place_id", None)
            updated = True
        if "venue_maps_url" in updated_blob:
            updated_blob.pop("venue_maps_url", None)
            updated = True

    if updated:
        maps_url = build_google_maps_url(
            _coerce_optional_str(updated_blob.get("venue_name")),
            _coerce_optional_str(updated_blob.get("venue_address")),
            _coerce_optional_str(updated_blob.get("venue_place_id")),
        )
        if maps_url:
            updated_blob["venue_maps_url"] = maps_url
        elif payload.venue_place_id is not None and "venue_maps_url" in updated_blob:
            updated_blob.pop("venue_maps_url", None)

    return updated


def _apply_search_blob_taxonomy(
    *,
    updated_blob: dict[str, Any],
    payload: PosterUpdatePayload,
) -> bool:
    updated = False

    if payload.ticketing_url is not None:
        updated_blob["ticketing_url"] = payload.ticketing_url
        updated = True

    if payload.event_type is not None:
        updated_blob["event_type"] = payload.event_type
        type_tags = updated_blob.get("type_tags") or []
        if isinstance(type_tags, list):
            lower = payload.event_type.lower() if payload.event_type else ""
            if lower and lower not in [t.lower() for t in type_tags]:
                updated_blob["type_tags"] = [lower, *type_tags]
        updated = True

    if payload.genres is not None:
        genre_tags = [g.lower() for g in payload.genres if isinstance(g, str)]
        updated_blob["genre_tags"] = genre_tags
        updated = True

    if payload.art_styles is not None:
        style_tags = [s.lower() for s in payload.art_styles if isinstance(s, str)]
        updated_blob["style_tags"] = style_tags
        updated = True

    return updated


async def _apply_search_blob_performer_updates(
    *,
    conn: asyncpg.Connection,
    poster_id: str,
    payload: PosterUpdatePayload,
    updated_blob: dict[str, Any],
) -> bool:
    if not payload.performers_add and not payload.performers_remove:
        return False

    rows = await conn.fetch(
        "SELECT performers FROM events WHERE poster_id = $1 LIMIT $2",
        poster_id,
        MAX_EVENTS_PER_POSTER,
    )
    performers: list[str] = []
    for row_item in rows:
        items = row_item.get("performers") or []
        if isinstance(items, list):
            performers.extend([str(item) for item in items if item])
    deduped = list(dict.fromkeys([p.strip() for p in performers if p.strip()]))
    updated_blob["participants"] = deduped
    updated_blob["artists"] = deduped
    return True


def _rebuild_full_text(search_blob: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("title", "venue_name", "venue_address"):
        value = search_blob.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())

    for key in ("participants", "tags", "genre_tags", "style_tags", "type_tags"):
        value = search_blob.get(key)
        if isinstance(value, list):
            parts.extend([str(item).strip() for item in value if str(item).strip()])

    return " ".join(parts)


__all__ = ["apply_update_request", "validate_update_fields", "PosterUpdatePayload"]
