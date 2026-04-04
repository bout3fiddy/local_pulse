"""CLI edit surface — authenticated endpoint for discovering editable fields."""

import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

from local_pulse.public_runtime.api.auth import verify_auth_token
from local_pulse.public_runtime.api.edit_routes import (
    OWNERSHIP_ERROR_MESSAGE,
    PUBLISHABLE_STATUSES,
)
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.services.serialization_service import (
    entity_to_dict,
    poster_media_to_dict,
    serialize_event_detail,
)
from local_pulse.public_runtime.utils.json_object_coercion import coerce_json_object

logger = logging.getLogger(__name__)
router = APIRouter()

_EVENT_EDITABLE_KEYS = frozenset(
    {
        "title",
        "description",
        "event_datetime",
        "event_datetimes",
        "location",
        "pricing",
        "is_cancelled",
        "is_sold_out",
        "is_postponed",
        "description_paragraphs",
        "genre_tags",
        "vibe_tags",
        "type_tags",
        "lineup_text",
        "embed_urls",
    }
)

_POSTER_EDITABLE_KEYS = frozenset(
    {
        "ticketing_url",
        "atmosphere_tags",
        "overall_theme",
    }
)

# These live only in search_blob, not on the Event/Poster domain models.
_BLOB_ONLY_KEYS = frozenset({"venue_city", "event_type"})

_ENTITY_EDITABLE_KEYS = frozenset({"description", "event_role", "social_media"})

_MEDIA_DISPLAY_KEYS = frozenset(
    {"id", "poster_id", "media_type", "sort_order", "is_primary", "media_url", "preview_url"}
)


def _pick(source: dict[str, Any], keys: frozenset[str]) -> dict[str, Any]:
    return {k: source.get(k) for k in keys}


def _entity_editable_view(entity: dict[str, Any]) -> dict[str, Any]:
    return {
        "entity_id": entity.get("entity_id"),
        "name": entity.get("name"),
        "entity_type": entity.get("entity_type"),
        **_pick(entity, _ENTITY_EDITABLE_KEYS),
    }


def _media_view(media: dict[str, Any]) -> dict[str, Any]:
    return _pick(media, _MEDIA_DISPLAY_KEYS)


def _extract_blob_fields(raw_blob: Any, poster_id: str) -> dict[str, Any]:
    """Extract blob-only editable fields from the search_blob JSONB."""
    blob = coerce_json_object(
        raw_blob,
        field_name="search_blob",
        record_id=poster_id,
        logger=logger,
    )
    if not blob:
        return dict.fromkeys(_BLOB_ONLY_KEYS)
    return {k: blob.get(k) for k in _BLOB_ONLY_KEYS}


@router.get("/api/cli/events/{poster_id}/editable")
async def get_cli_event_editable(
    poster_id: str,
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """Return current values of all editable fields for a published event.

    Requires authentication and poster ownership. Designed for CLI clients
    that want to discover what can be edited before issuing a PATCH.
    """
    try:
        UUID(poster_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid poster ID format") from None

    # Single metadata fetch covers ownership, status, and search_blob.
    poster_meta = await db.get_poster_metadata(poster_id)
    if not poster_meta:
        raise HTTPException(status_code=404, detail="Poster not found")
    owner = poster_meta.get("uploaded_by", "")
    if not owner or owner.lower().strip() != user_email.lower().strip():
        raise HTTPException(status_code=403, detail=OWNERSHIP_ERROR_MESSAGE)
    if poster_meta.get("status") not in PUBLISHABLE_STATUSES:
        raise HTTPException(status_code=409, detail="Poster is not ready for editing")

    detail = await db.get_event_detail(poster_id, owner_email=user_email)
    if detail is None:
        raise HTTPException(status_code=404, detail="Event not found")

    serialized = serialize_event_detail(detail, include_private=False)
    event_data = serialized["event"]
    poster_data = serialized["poster"]

    # Merge editable fields from event + poster + blob-only sources.
    event_fields: dict[str, Any] = {
        **_pick(event_data, _EVENT_EDITABLE_KEYS),
        **_pick(poster_data, _POSTER_EDITABLE_KEYS),
        **_extract_blob_fields(poster_meta.get("search_blob"), poster_id),
    }

    entities = [_entity_editable_view(entity_to_dict(p)) for p in (detail.performers or [])]
    if detail.venue:
        entities.append(_entity_editable_view(entity_to_dict(detail.venue)))

    media = [_media_view(poster_media_to_dict(m)) for m in (detail.poster_media or [])]

    return JSONResponse(
        content={
            "poster_id": poster_id,
            "event": event_fields,
            "entities": entities,
            "media": media,
            "endpoints": {
                "patch_event": f"PATCH /api/events/{poster_id}",
                "patch_entity": f"PATCH /api/poster/{poster_id}/entity/{{entity_id}}",
                "add_entity": f"POST /api/events/{poster_id}/entities",
                "remove_entity": f"DELETE /api/events/{poster_id}/entities/{{entity_id}}",
                "upload_media": f"POST /api/poster/{poster_id}/media",
                "replace_media": f"POST /api/poster/{poster_id}/media/{{media_id}}/replace",
                "sync_media": f"PUT /api/poster/{poster_id}/media",
                "delete_media": f"DELETE /api/poster/{poster_id}/media/{{media_id}}",
                "delete_poster": f"DELETE /api/poster/{poster_id}",
            },
        }
    )
