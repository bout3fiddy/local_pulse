"""Services for edit routes to keep handlers lean and focused."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from datetime import time as dt_time
from typing import Any, Protocol

import asyncpg
from pydantic import BaseModel

from apps.frontend.repositories import EventRepository, PerformerRepository
from apps.frontend.repositories.base import NOT_PROVIDED
from apps.frontend.services.venue_service import lookup_and_update_venue
from apps.frontend.utils.json_utils import parse_json_field
from apps.frontend.validators import validate_datetime, validate_door_time

logger = logging.getLogger(__name__)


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


__all__ = ["apply_update_request", "validate_update_fields", "PosterUpdatePayload"]
