from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any, Literal

import asyncpg

from apps.agentic_gateway.gateway.context_doc import build_context_doc_from_inputs
from apps.agentic_gateway.gateway.validate_pulse import validate_pulse_script
from apps.agentic_gateway.models.schemas import AgenticPacket, PosterPatch, VisionPatch
from apps.agentic_gateway.util.errors import NotFoundError, ValidationError
from apps.pipeline.enrichment.repositories.event_repository import EventRepository
from apps.pipeline.enrichment.services.vision_storage import VisionResultStorage, VisionStorageInput
from apps.shared.constants import (
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_REJECTED,
    UNKNOWN_REGION,
)
from apps.shared.locale_data import get_country_code
from apps.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)


def _merge_unique(existing: list[str] | None, incoming: list[str] | None) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for item in (existing or []) + (incoming or []):
        if not item:
            continue
        v = str(item).strip()
        if not v:
            continue
        key = v.lower()
        if key in seen:
            continue
        seen.add(key)
        merged.append(v)
    return merged


async def _column_exists(conn: asyncpg.Connection, *, table: str, column: str) -> bool:
    row = await conn.fetchrow(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_name = $1 AND column_name = $2
        LIMIT 1
        """,
        table,
        column,
    )
    return row is not None


async def _fetch_poster_row(conn: asyncpg.Connection, poster_id: str) -> asyncpg.Record:
    row = await conn.fetchrow("SELECT * FROM posters WHERE poster_id = $1", poster_id)
    if not row:
        raise NotFoundError(f"Poster not found: {poster_id}")
    return row


def _normalize_venue_data(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return None
        if isinstance(parsed, dict):
            return parsed
        return None
    try:
        # pydantic model
        return value.model_dump()  # type: ignore[attr-defined]
    except Exception:
        return None


def _extract_region_from_hint(location_hint: str | None) -> str | None:
    if not location_hint:
        return None

    parts = [part.strip() for part in location_hint.split(",") if part.strip()]
    for part in reversed(parts):
        region = get_country_code(part)
        if region:
            return region

    return get_country_code(location_hint)


def _derive_region(location_hint: str | None, venue_data: dict[str, Any] | None) -> str:
    candidates: list[str] = []
    if location_hint:
        candidates.append(location_hint)
    if venue_data and venue_data.get("address"):
        candidates.append(str(venue_data.get("address")))

    for candidate in candidates:
        region = _extract_region_from_hint(candidate)
        if region:
            return region

    return UNKNOWN_REGION


def _build_venue_data_from_location(location_hint: str | None) -> dict[str, Any] | None:
    if not location_hint:
        return None

    maps_url = build_google_maps_url(None, location_hint, None)
    return {
        "address": location_hint,
        "place_id": "",
        "google_maps_uri": maps_url or "",
        "provider": "google_places_autocomplete",
    }


def _merge_venue_data(
    existing: dict[str, Any] | None, incoming: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not incoming:
        return existing
    if not existing:
        return incoming

    merged = dict(existing)
    for key, value in incoming.items():
        if value is None:
            continue
        if not merged.get(key):
            merged[key] = value
    return merged


def _vision_result_dict(patch: VisionPatch) -> dict[str, Any]:
    return patch.vision_result if isinstance(patch.vision_result, dict) else {}


def _extract_poster_text(vision_result: dict[str, Any]) -> str:
    poster_text = vision_result.get("poster_text")
    return poster_text if isinstance(poster_text, str) else ""


def _build_context_doc_from_packet(packet: AgenticPacket, poster_row: asyncpg.Record) -> str:
    if packet.vision is None:
        return ""

    vision_result = _vision_result_dict(packet.vision)
    vision_context = vision_result.get("vision_context")
    return build_context_doc_from_inputs(
        poster_text=_extract_poster_text(vision_result),
        vision_context=vision_context if isinstance(vision_context, dict) else {},
        events=packet.events or packet.vision.extracted_events,
        entities=packet.entities or packet.vision.extracted_entities,
        scraped_content=(packet.poster.website_content if packet.poster else "") or "",
        user_provided_urls=(packet.poster.user_provided_urls if packet.poster else None),
        location_hint=(packet.poster.location_hint if packet.poster else None),
        extra_context=(packet.poster.extra_context if packet.poster else None),
        enriched_entities=None,
        website_url=(packet.poster.website_url if packet.poster else None)
        or poster_row.get("website_url"),
        ticketing_url=(packet.poster.ticketing_url if packet.poster else None)
        or poster_row.get("ticketing_url"),
        event_page_content="",
    )


def _resolve_compiled_region(packet: AgenticPacket, poster_row: asyncpg.Record) -> str | None:
    region = packet.compiled.region if packet.compiled else None
    if not region:
        region = (packet.poster.region if packet.poster else None) or poster_row.get("region")
    return region


def _resolve_compilation_venue_data(
    packet: AgenticPacket, poster_row: asyncpg.Record
) -> dict[str, Any] | None:
    if packet.poster and packet.poster.venue_data:
        return _normalize_venue_data(packet.poster.venue_data)
    return _normalize_venue_data(poster_row.get("venue_data"))


def _merge_search_blob_venue(search_blob: dict[str, Any], venue_data: dict[str, Any]) -> None:
    if not search_blob.get("venue_data"):
        search_blob["venue_data"] = venue_data
    if not search_blob.get("venue_maps_url"):
        maps = venue_data.get("google_maps_uri") if isinstance(venue_data, dict) else None
        search_blob["venue_maps_url"] = maps


def _resolve_moderation_fields(
    patch: VisionPatch,
) -> tuple[bool, str | None, dict[str, Any] | None]:
    moderation = _vision_result_dict(patch).get("moderation") or {}
    if not isinstance(moderation, dict):
        moderation = {}

    resolved_is_safe = (
        patch.is_safe if patch.is_safe is not None else bool(moderation.get("is_safe", True))
    )
    resolved_rejection_reason = (
        patch.rejection_reason
        if patch.rejection_reason is not None
        else moderation.get("rejection_reason")
    )
    resolved_rejection_details = (
        patch.rejection_details
        if patch.rejection_details is not None
        else moderation.get("rejection_details")
    )

    if resolved_rejection_details is not None and not isinstance(resolved_rejection_details, dict):
        resolved_rejection_details = {"detail": str(resolved_rejection_details)}

    return bool(resolved_is_safe), resolved_rejection_reason, resolved_rejection_details


def _apply_moderation_defaults(patch: VisionPatch) -> bool:
    resolved_is_safe, resolved_reason, resolved_details = _resolve_moderation_fields(patch)

    if patch.is_safe is None:
        patch.is_safe = bool(resolved_is_safe)
    if patch.rejection_reason is None and resolved_reason is not None:
        patch.rejection_reason = str(resolved_reason)
    if patch.rejection_details is None and resolved_details is not None:
        patch.rejection_details = resolved_details

    return bool(resolved_is_safe)


async def _apply_poster_patch(
    conn: asyncpg.Connection,
    *,
    poster_id: str,
    patch: PosterPatch,
    mode: Literal["merge", "overwrite"],
    actor_email: str | None,
    has_published_column: bool | None = None,
) -> None:
    # Fetch existing for merge semantics
    existing = await _fetch_poster_row(conn, poster_id)

    assignments: list[str] = []
    values: list[Any] = []

    def _set(col: str, val: Any, *, cast: str | None = None) -> None:
        if cast:
            assignments.append(f"{col} = ${len(values) + 1}::{cast}")
        else:
            assignments.append(f"{col} = ${len(values) + 1}")
        values.append(val)

    # URLs & content
    if patch.website_url is not None:
        _set("website_url", patch.website_url)
    if patch.website_source is not None:
        _set("website_source", patch.website_source)
    if patch.website_content is not None:
        _set("website_content", patch.website_content)

    if patch.user_provided_url is not None:
        _set("user_provided_url", patch.user_provided_url)

    if patch.user_provided_urls is not None:
        if mode == "merge":
            merged = _merge_unique(
                list(existing.get("user_provided_urls") or []), patch.user_provided_urls
            )
            _set("user_provided_urls", merged)
        else:
            _set("user_provided_urls", patch.user_provided_urls)

    # Context
    if patch.location_hint is not None:
        _set("location_hint", patch.location_hint)
    if patch.extra_context is not None:
        _set("extra_context", patch.extra_context)
    if patch.ticketing_url is not None:
        _set("ticketing_url", patch.ticketing_url)

    existing_venue_data = _normalize_venue_data(existing.get("venue_data"))
    incoming_venue_data = _normalize_venue_data(patch.venue_data)
    if incoming_venue_data is None and patch.location_hint is not None:
        incoming_venue_data = _build_venue_data_from_location(patch.location_hint)

    merged_venue_data = _merge_venue_data(existing_venue_data, incoming_venue_data)
    if incoming_venue_data is not None:
        if mode == "overwrite":
            merged_venue_data = incoming_venue_data
        if merged_venue_data is not None:
            _set("venue_data", json.dumps(merged_venue_data, ensure_ascii=False), cast="jsonb")

    if patch.region is not None:
        _set("region", patch.region)
    elif patch.location_hint is not None or patch.venue_data is not None:
        candidate_hint = (
            patch.location_hint
            if patch.location_hint is not None
            else existing.get("location_hint")
        )
        derived_region = _derive_region(candidate_hint, merged_venue_data)
        existing_region = existing.get("region")
        region_value = (
            existing_region
            if existing_region and existing_region != UNKNOWN_REGION
            else derived_region
        )
        if region_value:
            _set("region", region_value)

    if patch.enrichment_providers is not None:
        _set("enrichment_providers", patch.enrichment_providers)

    # Ownership / visibility
    if patch.uploaded_by is not None:
        _set("uploaded_by", patch.uploaded_by)

    if patch.published is not None and (
        has_published_column
        if has_published_column is not None
        else await _column_exists(conn, table="posters", column="published")
    ):
        _set("published", patch.published)

    # bookkeeping
    if actor_email:
        _set("last_edited_by", actor_email)
        _set("last_edited_at", datetime.utcnow())

    _set("updated_at", datetime.utcnow())

    if not assignments:
        return

    values.append(poster_id)
    sql = f"UPDATE posters SET {', '.join(assignments)} WHERE poster_id = ${len(values)}"
    await conn.execute(sql, *values)


async def _apply_vision_patch(
    conn: asyncpg.Connection,
    *,
    pool: asyncpg.Pool,
    poster_id: str,
    patch: VisionPatch,
) -> None:
    storage = VisionResultStorage(pool)
    vision_model = patch.vision_model or "agentic_gateway"
    context_doc = patch.context_document or ""
    processing_time = float(patch.processing_time or 0.0)
    resolved_is_safe, resolved_rejection_reason, resolved_rejection_details = (
        _resolve_moderation_fields(patch)
    )

    # VisionResultStorage expects rejection_details as TEXT.
    rejection_details_text = (
        json.dumps(resolved_rejection_details, ensure_ascii=False)
        if resolved_rejection_details is not None
        else None
    )

    input_data = VisionStorageInput(
        poster_id=poster_id,
        vision_model=vision_model,
        vision_result=patch.vision_result,
        context_doc=context_doc,
        processing_time=processing_time,
        is_safe=bool(resolved_is_safe),
        rejection_reason=resolved_rejection_reason,
        rejection_details=rejection_details_text,
    )

    await storage.store(input_data, conn=conn)

    event_type = None
    if resolved_is_safe and isinstance(patch.vision_result, dict):
        vision_context = patch.vision_result.get("vision_context")
        if isinstance(vision_context, dict):
            event_type = vision_context.get("event_type")
    if event_type:
        await storage.register_event_type(str(event_type))


def _compute_target_status(packet: AgenticPacket) -> str | None:
    if packet.vision is not None and packet.vision.is_safe is False:
        return POSTER_STATUS_REJECTED
    # Explicit compiled patch -> compiled
    if packet.compiled is not None:
        return POSTER_STATUS_COMPILED
    # Any enrichment artifacts -> enriched
    if packet.vision is not None or packet.events is not None or packet.entities is not None:
        return POSTER_STATUS_ENRICHED
    return None


async def _apply_events(
    conn: asyncpg.Connection,
    pool: asyncpg.Pool,
    *,
    poster_id: str,
    events: list[dict[str, Any]] | None,
    replace_events: bool,
    is_rejected: bool,
) -> None:
    if events is None:
        return
    if is_rejected:
        logger.info("Skipping event writes for rejected poster %s", poster_id)
        return
    if not replace_events:
        raise ValidationError("replace_events=false not supported in gateway yet")
    if not events:
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)
        return
    event_repo = EventRepository(pool)
    await event_repo.store_events(poster_id, events, conn=conn)


async def _apply_entities(
    conn: asyncpg.Connection,
    *,
    poster_id: str,
    entities: list[dict[str, Any]] | None,
    replace_entities: bool,
    is_rejected: bool,
) -> None:
    if entities is None:
        return
    if is_rejected:
        logger.info("Skipping entity writes for rejected poster %s", poster_id)
        return
    if not replace_entities:
        raise ValidationError("replace_entities=false not supported in gateway yet")
    await replace_entities(conn, poster_id=poster_id, entities=entities)


async def _apply_compiled_patch(
    conn: asyncpg.Connection,
    *,
    packet: AgenticPacket,
    poster_row: asyncpg.Record,
    actor_email: str | None,
    has_published_column: bool | None,
) -> None:
    if packet.compiled is None:
        return

    region = _resolve_compiled_region(packet, poster_row)

    valid, errors, sanitized, blob = validate_pulse_script(
        packet.compiled.compiled_pulse_script, region=region
    )
    if not valid:
        raise ValidationError(f"Pulse script validation failed: {errors}")

    search_blob = packet.compiled.search_blob or blob
    if search_blob is None:
        raise ValidationError("search_blob extraction returned null")

    venue_data = _resolve_compilation_venue_data(packet, poster_row)
    if venue_data and isinstance(search_blob, dict):
        _merge_search_blob_venue(search_blob, venue_data)

    published_override = packet.compiled.published

    assignments = [
        "compiled_pulse_script = $2",
        "compiled_at = NOW()",
        "search_blob = $3::jsonb",
        "status = $4",
        "updated_at = NOW()",
        "enriched_at = COALESCE(enriched_at, NOW())",
    ]
    values: list[Any] = [
        packet.poster_id,
        sanitized,
        json.dumps(search_blob, ensure_ascii=False),
        POSTER_STATUS_COMPILED,
    ]

    if actor_email:
        assignments.extend(["last_edited_by = $5", "last_edited_at = NOW()"])
        values.append(actor_email)

    if published_override is not None and (
        has_published_column
        if has_published_column is not None
        else await _column_exists(conn, table="posters", column="published")
    ):
        assignments.append(f"published = ${len(values) + 1}")
        values.append(bool(published_override))

    sql = f"UPDATE posters SET {', '.join(assignments)} WHERE poster_id = $1"
    await conn.execute(sql, *values)


async def apply_agentic_packet(pool: asyncpg.Pool, packet: AgenticPacket) -> dict[str, Any]:
    """Apply an AgenticPacket idempotently.

    - Deterministic: delete/replace events and entities if configured
    - Merge/overwrite semantics for a subset of poster fields
    - Optional validation + derived search_blob for compiled script
    """

    async with pool.acquire() as conn, conn.transaction():
        poster_row = await _fetch_poster_row(conn, packet.poster_id)
        has_published_column = await _column_exists(conn, table="posters", column="published")

        actor_email = packet.actor_email or (packet.poster.uploaded_by if packet.poster else None)

        # Poster patch first (so region/venue_data are available for downstream search_blob extraction)
        if packet.poster is not None:
            await _apply_poster_patch(
                conn,
                poster_id=packet.poster_id,
                patch=packet.poster,
                mode=packet.mode,
                actor_email=actor_email,
                has_published_column=has_published_column,
            )

        # Vision analysis (optional)
        is_rejected = False
        if packet.vision is not None:
            resolved_is_safe = _apply_moderation_defaults(packet.vision)
            is_rejected = resolved_is_safe is False
            if is_rejected:
                packet.vision.context_document = packet.vision.context_document or ""
            # If the agent didn't provide a context doc but provided enough inputs, build it.
            elif not packet.vision.context_document:
                packet.vision.context_document = _build_context_doc_from_packet(packet, poster_row)

            await _apply_vision_patch(
                conn,
                pool=pool,
                poster_id=packet.poster_id,
                patch=packet.vision,
            )

        await _apply_events(
            conn,
            pool,
            poster_id=packet.poster_id,
            events=packet.events,
            replace_events=packet.replace_events,
            is_rejected=is_rejected,
        )

        await _apply_entities(
            conn,
            poster_id=packet.poster_id,
            entities=packet.entities,
            replace_entities=packet.replace_entities,
            is_rejected=is_rejected,
        )

        await _apply_compiled_patch(
            conn,
            packet=packet,
            poster_row=poster_row,
            actor_email=actor_email,
            has_published_column=has_published_column,
        )

        # Status (if not already handled by compilation)
        if packet.compiled is None:
            target_status = _compute_target_status(packet)
            if target_status:
                await conn.execute(
                    """
                        UPDATE posters
                        SET status = $2,
                            updated_at = NOW(),
                            enriched_at = COALESCE(enriched_at, NOW())
                        WHERE poster_id = $1
                        """,
                    packet.poster_id,
                    target_status,
                )

        # Refresh poster row
        poster_row2 = await _fetch_poster_row(conn, packet.poster_id)

    return {
        "poster_id": packet.poster_id,
        "status": poster_row2.get("status") if poster_row2 else None,
        "compiled_at": poster_row2.get("compiled_at") if poster_row2 else None,
        "updated_at": poster_row2.get("updated_at") if poster_row2 else None,
    }
