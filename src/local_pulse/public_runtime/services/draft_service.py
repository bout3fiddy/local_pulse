"""Draft normalization and persistence orchestration for frontend routes."""

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from fastapi import HTTPException

from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


class DraftRequestLike(Protocol):
    model_fields_set: set[str]

    def model_dump(self, **_kwargs: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class DraftDeletionPlan:
    media_paths: tuple[str, ...]


def normalize_draft_urls(urls: list[Any] | None) -> list[str]:
    if not urls:
        return []
    return [str(url) for url in urls]


def parse_json_field(raw_value: Any, *, field_name: str, draft_id: str | None) -> Any:
    if raw_value is None:
        return None
    if isinstance(raw_value, (dict, list)):
        return raw_value
    if isinstance(raw_value, str):
        try:
            return json.loads(raw_value)
        except json.JSONDecodeError as exc:
            logger.warning(
                "Failed to parse %s for draft_id=%s: %s",
                field_name,
                draft_id,
                exc,
            )
            return raw_value
    return raw_value


def normalize_metadata(raw_value: Any, *, draft_id: str | None) -> dict[str, Any] | None:
    parsed = parse_json_field(raw_value, field_name="metadata", draft_id=draft_id)
    if parsed is None:
        return None
    if isinstance(parsed, dict):
        return parsed
    logger.warning(
        "Unexpected metadata type for draft_id=%s: %s",
        draft_id,
        type(parsed).__name__,
    )
    return None


def normalize_urls_output(raw_value: Any, *, draft_id: str | None) -> list[str]:
    parsed = parse_json_field(raw_value, field_name="urls", draft_id=draft_id)
    if parsed is None:
        return []
    if isinstance(parsed, list):
        return [str(url) for url in parsed if isinstance(url, str) and url.strip()]
    if isinstance(parsed, str):
        trimmed = parsed.strip()
        if trimmed:
            return [trimmed]
    logger.warning(
        "Unexpected urls type for draft_id=%s: %s",
        draft_id,
        type(parsed).__name__,
    )
    return []


def serialize_draft_row(row: dict[str, Any]) -> dict[str, Any]:
    draft_id = str(row.get("id")) if row.get("id") else None
    payload = dict(row)
    payload["urls"] = normalize_urls_output(row.get("urls"), draft_id=draft_id)
    payload["metadata"] = normalize_metadata(row.get("metadata"), draft_id=draft_id)
    if "event_data" in row:
        payload["event_data"] = parse_json_field(
            row.get("event_data"), field_name="event_data", draft_id=draft_id
        )
    return payload


def build_draft_update_fields(request: DraftRequestLike, _user_id: str) -> dict[str, Any]:
    data = request.model_dump(exclude_unset=True)
    if "urls" in data:
        data["urls"] = normalize_draft_urls(data.get("urls"))
    if "ticket_url" in data and data.get("ticket_url") is not None:
        data["ticket_url"] = str(data["ticket_url"])
    if "metadata" in data and data.get("metadata") is not None:
        data["metadata"] = json.dumps(data["metadata"])
    if "event_data" in data and data.get("event_data") is not None:
        data["event_data"] = json.dumps(data["event_data"])
    return data


def build_update_params(
    update_fields: dict[str, Any],
    *,
    provided_fields: set[str],
    draft_id: UUID,
    user_email: str,
) -> list[Any]:
    def provided(field: str) -> bool:
        return field in provided_fields

    def value(field: str) -> Any:
        return update_fields.get(field)

    urls_payload = None
    if provided("urls"):
        urls_payload = json.dumps(update_fields.get("urls", []))

    return [
        provided("urls"),
        urls_payload,
        provided("ticket_url"),
        value("ticket_url"),
        provided("location_hint"),
        value("location_hint"),
        provided("extra_context"),
        value("extra_context"),
        provided("status"),
        value("status"),
        provided("error_message"),
        value("error_message"),
        provided("metadata"),
        value("metadata"),
        provided("event_data"),
        value("event_data"),
        draft_id,
        user_email,
    ]


class DraftService:
    async def create_draft(
        self,
        *,
        conn: Any,
        request: DraftRequestLike,
        user_email: str,
        user_id: str,
    ) -> dict[str, Any] | None:
        data = build_draft_update_fields(request, user_id)
        urls_payload = json.dumps(data.get("urls", []))
        row = await conn.fetchrow(
            """
            INSERT INTO poster_drafts (
                user_email, urls, ticket_url,
                location_hint, extra_context, status, error_message, metadata,
                event_data,
                created_at, updated_at
            )
            VALUES (
                $1, $2::jsonb, $3, $4, $5, $6, $7,
                COALESCE($8::jsonb, '{}'::jsonb),
                $9::jsonb,
                NOW(), NOW()
            )
            RETURNING id, user_email, urls, ticket_url,
                      location_hint, extra_context, status, error_message, metadata,
                      event_data,
                      created_at, updated_at
            """,
            user_email,
            urls_payload,
            data.get("ticket_url"),
            data.get("location_hint"),
            data.get("extra_context"),
            data.get("status", "uploading"),
            data.get("error_message"),
            data.get("metadata"),
            data.get("event_data"),
        )
        if not row:
            return None
        return serialize_draft_row(dict(row))

    async def update_draft(
        self,
        *,
        conn: Any,
        draft_id: UUID,
        request: DraftRequestLike,
        user_email: str,
        user_id: str,
        update_fields: dict[str, Any] | None = None,
        provided_fields: set[str] | None = None,
    ) -> dict[str, Any] | None:
        resolved_update_fields = (
            update_fields
            if update_fields is not None
            else build_draft_update_fields(request, user_id)
        )
        if not resolved_update_fields:
            raise HTTPException(status_code=400, detail="No fields to update")
        resolved_provided_fields = (
            provided_fields if provided_fields is not None else set(request.model_fields_set)
        )

        params = build_update_params(
            resolved_update_fields,
            provided_fields=resolved_provided_fields,
            draft_id=draft_id,
            user_email=user_email,
        )
        row = await conn.fetchrow(
            """
            UPDATE poster_drafts
            SET urls = CASE WHEN $1 THEN $2::jsonb ELSE urls END,
                ticket_url = CASE WHEN $3 THEN $4 ELSE ticket_url END,
                location_hint = CASE WHEN $5 THEN $6 ELSE location_hint END,
                extra_context = CASE WHEN $7 THEN $8 ELSE extra_context END,
                status = CASE WHEN $9 THEN $10 ELSE status END,
                error_message = CASE WHEN $11 THEN $12 ELSE error_message END,
                metadata = CASE WHEN $13 THEN $14::jsonb ELSE metadata END,
                event_data = CASE WHEN $15 THEN $16::jsonb ELSE event_data END,
                updated_at = NOW()
            WHERE id = $17
              AND user_email = $18
            RETURNING id, user_email, urls, ticket_url,
                      location_hint, extra_context, status, error_message, metadata,
                      event_data,
                      created_at, updated_at
            """,
            *params,
        )
        if not row:
            return None
        return serialize_draft_row(dict(row))

    async def delete_draft(
        self,
        *,
        conn: Any,
        draft_id: UUID,
        user_email: str,
    ) -> DraftDeletionPlan | None:
        media_rows = await conn.fetch(
            """
            SELECT m.storage_path, m.preview_path
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.created_at ASC
            LIMIT $3
            """,
            draft_id,
            user_email,
            settings.max_poster_media_files,
        )
        row = await conn.fetchrow(
            """
            DELETE FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            RETURNING metadata
            """,
            draft_id,
            user_email,
        )
        if not row:
            return None

        draft_metadata = normalize_metadata(row.get("metadata"), draft_id=str(draft_id))
        poster_id = draft_metadata.get("poster_id") if draft_metadata else None
        if poster_id:
            poster_row = await conn.fetchrow(
                "SELECT published FROM posters WHERE poster_id = $1 AND uploaded_by = $2",
                poster_id,
                user_email,
            )
            if poster_row and not poster_row.get("published"):
                await conn.execute(
                    "DELETE FROM posters WHERE poster_id = $1 AND uploaded_by = $2",
                    poster_id,
                    user_email,
                )

        media_paths: set[str] = set()
        for media_row in media_rows:
            storage_path = media_row.get("storage_path")
            preview_path = media_row.get("preview_path")
            if storage_path:
                media_paths.add(storage_path)
            if preview_path:
                media_paths.add(preview_path)

        return DraftDeletionPlan(
            media_paths=tuple(sorted(media_paths)),
        )
