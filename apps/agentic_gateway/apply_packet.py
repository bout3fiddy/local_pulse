from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

import asyncpg

from apps.agentic_gateway.context_doc import build_context_doc_from_inputs
from apps.agentic_gateway.entity_store import replace_entities
from apps.agentic_gateway.errors import NotFoundError, ValidationError
from apps.agentic_gateway.schemas import AgenticPacket, PosterPatch, VisionPatch
from apps.agentic_gateway.validate_pulse import validate_pulse_script
from apps.pipeline.enrichment.repositories.event_repository import EventRepository
from apps.pipeline.enrichment.services.vision_storage import VisionResultStorage, VisionStorageInput
from apps.shared.constants import POSTER_STATUS_COMPILED, POSTER_STATUS_ENRICHED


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


async def _apply_poster_patch(
    conn: asyncpg.Connection,
    *,
    poster_id: str,
    patch: PosterPatch,
    mode: Literal["merge", "overwrite"],
    actor_email: str | None,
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

    if patch.region is not None:
        _set("region", patch.region)

    venue_data = _normalize_venue_data(patch.venue_data)
    if venue_data is not None:
        _set("venue_data", json.dumps(venue_data, ensure_ascii=False), cast="jsonb")

    if patch.enrichment_providers is not None:
        _set("enrichment_providers", patch.enrichment_providers)

    # Ownership / visibility
    if patch.uploaded_by is not None:
        _set("uploaded_by", patch.uploaded_by)

    if patch.published is not None and await _column_exists(
        conn, table="posters", column="published"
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

    # VisionResultStorage expects rejection_details as TEXT.
    rejection_details_text = (
        json.dumps(patch.rejection_details, ensure_ascii=False)
        if patch.rejection_details is not None
        else None
    )

    input_data = VisionStorageInput(
        poster_id=poster_id,
        vision_model=vision_model,
        vision_result=patch.vision_result,
        context_doc=context_doc,
        processing_time=processing_time,
        is_safe=True if patch.is_safe is None else bool(patch.is_safe),
        rejection_reason=patch.rejection_reason,
        rejection_details=rejection_details_text,
    )

    await storage.store(input_data, conn=conn)


def _compute_target_status(packet: AgenticPacket) -> str | None:
    # Explicit compiled patch -> compiled
    if packet.compiled is not None:
        return POSTER_STATUS_COMPILED
    # Any enrichment artifacts -> enriched
    if packet.vision is not None or packet.events is not None or packet.entities is not None:
        return POSTER_STATUS_ENRICHED
    return None


async def apply_agentic_packet(pool: asyncpg.Pool, packet: AgenticPacket) -> dict[str, Any]:
    """Apply an AgenticPacket idempotently.

    - Deterministic: delete/replace events and entities if configured
    - Merge/overwrite semantics for a subset of poster fields
    - Optional validation + derived search_blob for compiled script
    """

    async with pool.acquire() as conn, conn.transaction():
        poster_row = await _fetch_poster_row(conn, packet.poster_id)

        actor_email = packet.actor_email or (packet.poster.uploaded_by if packet.poster else None)

        # Poster patch first (so region/venue_data are available for downstream search_blob extraction)
        if packet.poster is not None:
            await _apply_poster_patch(
                conn,
                poster_id=packet.poster_id,
                patch=packet.poster,
                mode=packet.mode,
                actor_email=actor_email,
            )

        # Vision analysis (optional)
        if packet.vision is not None:
            # If the agent didn't provide a context doc but provided enough inputs, build it.
            if not packet.vision.context_document:
                poster_text = (
                    packet.vision.vision_result.get("poster_text")
                    if isinstance(packet.vision.vision_result, dict)
                    else ""
                )
                ctx = build_context_doc_from_inputs(
                    poster_text=poster_text or "",
                    vision_context=packet.vision.vision_result.get("vision_context")
                    if isinstance(packet.vision.vision_result, dict)
                    else {},
                    events=packet.events or packet.vision.extracted_events,
                    entities=packet.entities or packet.vision.extracted_entities,
                    scraped_content=(packet.poster.website_content if packet.poster else "") or "",
                    user_provided_urls=(
                        packet.poster.user_provided_urls if packet.poster else None
                    ),
                    location_hint=(packet.poster.location_hint if packet.poster else None),
                    extra_context=(packet.poster.extra_context if packet.poster else None),
                    enriched_entities=None,
                    website_url=(packet.poster.website_url if packet.poster else None)
                    or poster_row.get("website_url"),
                    ticketing_url=(packet.poster.ticketing_url if packet.poster else None)
                    or poster_row.get("ticketing_url"),
                    event_page_content="",
                )
                packet.vision.context_document = ctx  # type: ignore[misc]

            await _apply_vision_patch(
                conn,
                pool=pool,
                poster_id=packet.poster_id,
                patch=packet.vision,
            )

        # Events
        if packet.events is not None:
            if packet.replace_events:
                if not packet.events:
                    await conn.execute("DELETE FROM events WHERE poster_id = $1", packet.poster_id)
                else:
                    event_repo = EventRepository(pool)
                    await event_repo.store_events(packet.poster_id, packet.events, conn=conn)
            else:
                raise ValidationError("replace_events=false not supported in gateway yet")

        # Entities
        if packet.entities is not None:
            if packet.replace_entities:
                await replace_entities(conn, poster_id=packet.poster_id, entities=packet.entities)
            else:
                raise ValidationError("replace_entities=false not supported in gateway yet")

        # Compilation
        if packet.compiled is not None:
            # Determine region
            region = packet.compiled.region
            if not region:
                # Pull from poster patch, else existing
                region = (packet.poster.region if packet.poster else None) or poster_row.get(
                    "region"
                )

            valid, errors, sanitized, blob = validate_pulse_script(
                packet.compiled.compiled_pulse_script, region=region
            )
            if not valid:
                raise ValidationError(f"Pulse script validation failed: {errors}")

            search_blob = packet.compiled.search_blob or blob
            if search_blob is None:
                raise ValidationError("search_blob extraction returned null")

            # Merge venue_data into search_blob (same intent as CompilerRepository)
            venue_data = (
                _normalize_venue_data(packet.poster.venue_data)
                if packet.poster and packet.poster.venue_data
                else None
            ) or _normalize_venue_data(poster_row.get("venue_data"))

            if venue_data and isinstance(search_blob, dict):
                # do not clobber if compiler already set it
                if not search_blob.get("venue_data"):
                    search_blob["venue_data"] = venue_data
                if not search_blob.get("venue_maps_url"):
                    maps = None
                    if isinstance(venue_data, dict):
                        maps = venue_data.get("google_maps_uri")
                    search_blob["venue_maps_url"] = maps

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

            if published_override is not None and await _column_exists(
                conn, table="posters", column="published"
            ):
                assignments.append(f"published = ${len(values) + 1}")
                values.append(bool(published_override))

            sql = f"UPDATE posters SET {', '.join(assignments)} WHERE poster_id = $1"
            await conn.execute(sql, *values)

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
