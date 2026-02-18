"""Tool handlers for Local Pulse MCP."""

from __future__ import annotations

import json
import logging
import mimetypes
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from apps.frontend.database import db as frontend_db
from apps.frontend.services.seo_url_service import to_absolute_url
from apps.frontend.services.serialization_service import serialize_event_detail
from apps.mcp.protocol.errors import MCPError, forbidden, invalid_params
from apps.mcp.security.tokens import MCPPrincipal
from apps.mcp.services.url_builder import (
    build_draft_editor_url,
    build_event_frontend_url_from_detail,
    build_event_frontend_url_from_summary,
)
from apps.mcp.settings import get_mcp_settings
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import (
    CapabilitiesGetArgs,
    DraftAttachMediaArgs,
    DraftCreateArgs,
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    EventDetailArgs,
    EventSummaryArgs,
    LinksOpenArgs,
    MediaCommitUploadArgs,
    MediaCreateUploadSessionArgs,
    SearchEventsArgs,
)
from apps.shared.constants import DRAFTS_PAGE_LIMIT
from apps.shared.settings import settings
from apps.shared.supabase_client import create_signed_upload_storage_url, get_storage_object_info
from apps.shared.url_validator import URLValidationError, validate_url_safe

logger = logging.getLogger(__name__)

DRAFT_RETURN_COLUMNS = """
    id, user_email, image_storage_path, urls, ticket_url, location_hint, extra_context,
    status, error_message, metadata, created_at, updated_at
"""
MAX_FILE_EXTENSION_CHARS = 8


def _require_pool():
    pool = frontend_db.pool
    if pool is None:
        raise MCPError(code=-32603, message="Database unavailable", http_status=500)
    return pool


def _require_principal(context: ToolContext) -> MCPPrincipal:
    principal = context.principal
    if not isinstance(principal, MCPPrincipal):
        raise MCPError(code=-32001, message="Authentication required", http_status=401)
    return principal


def _parse_uuid(value: str, field_name: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise invalid_params(f"{field_name} must be a valid UUID") from exc


def _normalize_json_field(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _serialize_draft_row(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row)
    payload["id"] = str(payload.get("id"))
    payload["urls"] = _normalize_json_field(payload.get("urls")) or []
    payload["metadata"] = _normalize_json_field(payload.get("metadata")) or {}
    if payload.get("created_at"):
        payload["created_at"] = payload["created_at"].isoformat()
    if payload.get("updated_at"):
        payload["updated_at"] = payload["updated_at"].isoformat()
    payload["editor_url"] = build_draft_editor_url(payload["id"])
    return payload


def _compact_event_card(event: Any) -> dict[str, Any]:
    event_datetime = event.event_datetime.isoformat() if event.event_datetime else None
    return {
        "poster_id": event.poster_id,
        "title": event.title,
        "event_datetime": event_datetime,
        "location": event.location,
        "venue_name": event.venue_name,
        "venue_city": event.venue_city,
        "genres": event.genres,
        "frontend_url": build_event_frontend_url_from_summary(event),
    }


def _extract_venue_city(detail: dict[str, Any]) -> str | None:
    venue = detail.get("venue")
    if not isinstance(venue, dict):
        return None
    google_places = venue.get("google_places")
    if not isinstance(google_places, dict):
        return None
    city = google_places.get("city")
    return city if isinstance(city, str) and city.strip() else None


def _truncate_text(value: str | None, *, max_chars: int) -> tuple[str | None, bool]:
    if value is None:
        return None, False
    if len(value) <= max_chars:
        return value, False
    return value[:max_chars], True


def _draft_compact(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": draft["id"],
        "status": draft.get("status"),
        "location_hint": draft.get("location_hint"),
        "updated_at": draft.get("updated_at"),
        "editor_url": draft["editor_url"],
    }


def _build_storage_suffix(
    *,
    filename: str | None,
    content_type: str,
    media_type: str,
) -> str:
    if filename and "." in filename:
        extension = filename.rsplit(".", 1)[1].strip().lower()
        if extension.isalnum() and len(extension) <= MAX_FILE_EXTENSION_CHARS:
            return f".{extension}"

    guessed = mimetypes.guess_extension(content_type.strip().lower())
    if guessed:
        return guessed

    return ".mp4" if media_type == "video" else ".bin"


def _parse_handle(handle: str, prefix: str) -> UUID:
    marker = f"{prefix}_"
    if not handle.startswith(marker):
        raise invalid_params(f"{prefix} handle format is invalid")
    raw = handle[len(marker) :]
    return _parse_uuid(raw, "handle")


async def _fetch_draft_for_owner(*, draft_id: UUID, user_email: str) -> dict[str, Any] | None:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            SELECT {DRAFT_RETURN_COLUMNS}
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )
    return dict(row) if row else None


def _draft_update_payload(args: DraftUpdateArgs | DraftSaveArgs) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if getattr(args, "urls", None) is not None:
        updates["urls"] = json.dumps(args.urls)
    if getattr(args, "ticket_url", None) is not None:
        updates["ticket_url"] = args.ticket_url
    if getattr(args, "location_hint", None) is not None:
        updates["location_hint"] = args.location_hint
    if getattr(args, "extra_context", None) is not None:
        updates["extra_context"] = args.extra_context
    if getattr(args, "status", None) is not None:
        updates["status"] = args.status
    if getattr(args, "error_message", None) is not None:
        updates["error_message"] = args.error_message
    if getattr(args, "metadata", None) is not None:
        updates["metadata"] = json.dumps(args.metadata)
    return updates


async def _update_draft_row(
    *,
    draft_id: UUID,
    user_email: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    if not updates:
        return await _fetch_draft_for_owner(draft_id=draft_id, user_email=user_email)

    column_types = {"urls": "::jsonb", "metadata": "::jsonb"}
    values: list[Any] = []
    set_parts: list[str] = []
    index = 1
    for column, value in updates.items():
        cast = column_types.get(column, "")
        set_parts.append(f"{column} = ${index}{cast}")
        values.append(value)
        index += 1

    set_parts.append("updated_at = NOW()")
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            UPDATE poster_drafts
            SET {", ".join(set_parts)}
            WHERE id = ${index}
              AND user_email = ${index + 1}
            RETURNING {DRAFT_RETURN_COLUMNS}
            """,
            *values,
            draft_id,
            user_email,
        )
    return dict(row) if row else None


async def capabilities_get_handler(
    _args: CapabilitiesGetArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return static capabilities metadata."""

    mcp_settings = get_mcp_settings()
    write_tools = [
        "lp.drafts.list",
        "lp.drafts.create_from_input",
        "lp.drafts.update",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.drafts.save",
    ]
    read_tools = [
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.links.open",
    ]
    return {
        "version": "v1",
        "read_tools": read_tools,
        "write_tools": write_tools,
        "auth": {
            "write_scope": mcp_settings.write_scope,
            "token_ttl_days": mcp_settings.token_ttl_days,
            "max_active_tokens_per_user": mcp_settings.max_active_tokens_per_user,
        },
        "links": {
            "onboarding_url": to_absolute_url("/mcp"),
            "website_url": to_absolute_url("/"),
        },
    }


async def search_events_handler(args: SearchEventsArgs, _context: ToolContext) -> dict[str, Any]:
    """Search events with compact payloads and cursor pagination."""

    mcp_settings = get_mcp_settings()
    limit = min(args.limit, mcp_settings.max_search_limit)
    cursor = args.cursor
    max_window = mcp_settings.max_search_window
    if cursor >= max_window:
        return {"results": [], "cursor": cursor, "next_cursor": None}

    fetch_limit = min(cursor + limit + 1, max_window)
    events = await frontend_db.search_events(
        query=args.query,
        limit=fetch_limit,
        time_intent=args.time_intent,
        city=args.city,
        timezone=args.timezone,
    )
    page = events[cursor : cursor + limit]
    has_more = len(events) > (cursor + limit)
    return {
        "results": [_compact_event_card(event) for event in page],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def events_get_summary_handler(
    args: EventSummaryArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Fetch compact summary for one event."""

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    detail_payload = serialize_event_detail(
        detail, include_private=False, log_context="mcp.summary"
    )
    frontend_url = build_event_frontend_url_from_detail(detail)
    return {
        "poster_id": args.poster_id,
        "title": detail.event.title,
        "event_datetime": detail.event.event_datetime.isoformat()
        if detail.event.event_datetime
        else None,
        "location": detail.event.location,
        "venue_city": _extract_venue_city(detail_payload),
        "performers": [performer.name for performer in detail.performers],
        "frontend_url": frontend_url,
    }


async def events_get_detail_handler(args: EventDetailArgs, _context: ToolContext) -> dict[str, Any]:
    """Fetch sectioned event detail with bounded text payloads."""

    mcp_settings = get_mcp_settings()
    if len(args.sections) > mcp_settings.max_detail_sections:
        raise invalid_params(f"sections exceeds limit ({mcp_settings.max_detail_sections})")

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    serialized = serialize_event_detail(detail, include_private=False, log_context="mcp.detail")
    frontend_url = build_event_frontend_url_from_detail(detail)
    section_payload: dict[str, Any] = {}
    unique_sections = list(dict.fromkeys(args.sections))

    for section in unique_sections:
        if section == "event":
            section_payload["event"] = serialized["event"]
        elif section == "poster":
            section_payload["poster"] = {
                "poster_id": serialized["poster"]["poster_id"],
                "status": serialized["poster"]["status"],
                "poster_url": serialized["poster_url"],
            }
        elif section == "performers":
            section_payload["performers"] = serialized["performers"]
        elif section == "venue":
            section_payload["venue"] = serialized["venue"]
        elif section == "media":
            section_payload["media"] = serialized["poster_media"]
        elif section == "links":
            section_payload["links"] = {
                "frontend_url": frontend_url,
                "event_page_url": serialized["event"].get("event_page_url"),
            }
        elif section == "pulse_script":
            truncated_text, truncated = _truncate_text(
                serialized["poster"].get("compiled_pulse_script"),
                max_chars=mcp_settings.max_detail_text_chars,
            )
            section_payload["pulse_script"] = {
                "text": truncated_text,
                "truncated": truncated,
            }

    return {
        "poster_id": args.poster_id,
        "frontend_url": frontend_url,
        "sections": section_payload,
        "available_sections": [
            "event",
            "poster",
            "performers",
            "venue",
            "media",
            "pulse_script",
            "links",
        ],
    }


async def drafts_list_handler(args: DraftListArgs, context: ToolContext) -> dict[str, Any]:
    """List caller-owned drafts."""

    principal = _require_principal(context)
    pool = _require_pool()
    limit = min(args.limit, DRAFTS_PAGE_LIMIT)
    cursor = args.cursor

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT {DRAFT_RETURN_COLUMNS}
            FROM poster_drafts
            WHERE user_email = $1
            ORDER BY updated_at DESC
            LIMIT $2
            OFFSET $3
            """,
            principal.user_email,
            limit + 1,
            cursor,
        )

    has_more = len(rows) > limit
    drafts = [_serialize_draft_row(dict(row)) for row in rows[:limit]]
    return {
        "results": [_draft_compact(draft) for draft in drafts],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def drafts_create_from_input_handler(
    args: DraftCreateArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create draft for authenticated principal."""

    principal = _require_principal(context)
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            INSERT INTO poster_drafts (
                user_email, urls, ticket_url, location_hint, extra_context, status, error_message,
                metadata, created_at, updated_at
            )
            VALUES ($1, $2::jsonb, $3, $4, $5, $6, $7, $8::jsonb, NOW(), NOW())
            RETURNING {DRAFT_RETURN_COLUMNS}
            """,
            principal.user_email,
            json.dumps(args.urls),
            args.ticket_url,
            args.location_hint,
            args.extra_context,
            args.status,
            args.error_message,
            json.dumps(args.metadata),
        )
    if not row:
        raise MCPError(code=-32603, message="Failed to create draft", http_status=500)

    draft = _serialize_draft_row(dict(row))
    return {"draft": draft, "editor_url": draft["editor_url"]}


async def drafts_update_handler(args: DraftUpdateArgs, context: ToolContext) -> dict[str, Any]:
    """Update caller-owned draft."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    updates = _draft_update_payload(args)
    if not updates:
        raise invalid_params("No fields to update")

    row = await _update_draft_row(
        draft_id=draft_id,
        user_email=principal.user_email,
        updates=updates,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    return {"draft": draft, "editor_url": draft["editor_url"]}


async def media_create_upload_session_handler(
    args: MediaCreateUploadSessionArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create a signed upload session bound to a draft owner."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    pool = _require_pool()

    async with pool.acquire() as conn:
        owner = await conn.fetchval(
            """
            SELECT 1
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            principal.user_email,
        )
        if not owner:
            raise MCPError(code=-32004, message="Draft not found", http_status=404)

        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_draft_media
            WHERE draft_id = $1
            """,
            draft_id,
        )
        total_count = int((counts or {}).get("total") or 0)
        video_count = int((counts or {}).get("videos") or 0)
        if total_count + 1 > settings.max_poster_media_files:
            raise invalid_params("Draft media limit reached")
        if args.media_type == "video" and video_count + 1 > settings.max_poster_video_files:
            raise invalid_params("Draft video limit reached")

    suffix = _build_storage_suffix(
        filename=args.filename,
        content_type=args.content_type,
        media_type=args.media_type,
    )
    object_path = f"{principal.user_id}/{uuid4().hex}{suffix}"
    mcp_settings = get_mcp_settings()
    signed = await create_signed_upload_storage_url(
        settings.drafts_bucket_name,
        object_path,
        expires_in_seconds=mcp_settings.upload_session_ttl_seconds,
    )

    session_id = uuid4()
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=mcp_settings.upload_session_ttl_seconds
    )
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO mcp_upload_sessions (
                id,
                user_id,
                draft_id,
                media_type,
                object_path,
                expected_mime,
                expected_size_bytes,
                checksum_sha256,
                requested_sort_order,
                requested_is_primary,
                status,
                expires_at,
                created_at,
                updated_at
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                'created', $11, NOW(), NOW()
            )
            """,
            session_id,
            principal.user_id,
            draft_id,
            args.media_type,
            object_path,
            args.content_type,
            args.size_bytes,
            args.checksum_sha256,
            args.sort_order,
            args.is_primary,
            expires_at,
        )

    return {
        "upload_handle": f"lp_upload_{session_id}",
        "upload_url": signed["upload_url"],
        "method": "PUT",
        "expires_at": expires_at.isoformat(),
        "draft_id": args.draft_id,
        "constraints": {
            "media_type": args.media_type,
            "content_type": args.content_type,
            "size_bytes": args.size_bytes,
        },
        "editor_url": build_draft_editor_url(args.draft_id),
    }


def _extract_storage_size(storage_info: dict[str, Any]) -> int | None:
    direct_size = storage_info.get("size")
    if isinstance(direct_size, int):
        return direct_size
    if isinstance(direct_size, str) and direct_size.isdigit():
        return int(direct_size)
    metadata = storage_info.get("metadata")
    if isinstance(metadata, dict):
        size = metadata.get("size")
        if isinstance(size, int):
            return size
        if isinstance(size, str) and size.isdigit():
            return int(size)
    return None


def _extract_storage_mime(storage_info: dict[str, Any]) -> str | None:
    mime = storage_info.get("mimetype")
    if isinstance(mime, str) and mime.strip():
        return mime
    metadata = storage_info.get("metadata")
    if isinstance(metadata, dict):
        metadata_mime = metadata.get("mimetype")
        if isinstance(metadata_mime, str) and metadata_mime.strip():
            return metadata_mime
    return None


async def media_commit_upload_handler(
    args: MediaCommitUploadArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate and mark upload session as committed."""

    principal = _require_principal(context)
    session_id = _parse_handle(args.upload_handle, "lp_upload")
    pool = _require_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT *
            FROM mcp_upload_sessions
            WHERE id = $1
              AND user_id = $2
            LIMIT 1
            """,
            session_id,
            principal.user_id,
        )
        if not row:
            raise MCPError(code=-32004, message="Upload session not found", http_status=404)
        if row.get("status") != "created":
            raise invalid_params("Upload session is no longer commitable")
        expires_at = row.get("expires_at")
        if not expires_at or expires_at <= datetime.now(timezone.utc):
            raise invalid_params("Upload session has expired")

    storage_info = await get_storage_object_info(
        settings.drafts_bucket_name,
        str(row["object_path"]),
    )
    actual_size = _extract_storage_size(storage_info) or args.actual_size_bytes
    expected_size = int(row.get("expected_size_bytes") or 0)
    if actual_size is not None and expected_size and actual_size != expected_size:
        raise invalid_params("Uploaded object size does not match session constraints")

    actual_mime = (_extract_storage_mime(storage_info) or args.actual_content_type or "").lower()
    expected_mime = str(row.get("expected_mime") or "").lower()
    if actual_mime and expected_mime and actual_mime != expected_mime:
        raise invalid_params("Uploaded object content_type does not match session constraints")

    expected_checksum = row.get("checksum_sha256")
    if expected_checksum and args.checksum_sha256 and expected_checksum != args.checksum_sha256:
        raise invalid_params("checksum_sha256 does not match upload session")

    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE mcp_upload_sessions
            SET status = 'committed',
                committed_at = NOW(),
                updated_at = NOW()
            WHERE id = $1
              AND user_id = $2
            """,
            session_id,
            principal.user_id,
        )

    return {
        "media_handle": f"lp_media_{session_id}",
        "upload_handle": args.upload_handle,
        "draft_id": str(row["draft_id"]),
        "media_type": row["media_type"],
        "object_path": row["object_path"],
        "editor_url": build_draft_editor_url(str(row["draft_id"])),
    }


async def drafts_attach_media_handler(
    args: DraftAttachMediaArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Attach committed media handle to caller-owned draft."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    session_id = _parse_handle(args.media_handle, "lp_media")
    pool = _require_pool()

    async with pool.acquire() as conn, conn.transaction():
        session_row = await conn.fetchrow(
            """
            SELECT *
            FROM mcp_upload_sessions
            WHERE id = $1
              AND user_id = $2
            FOR UPDATE
            """,
            session_id,
            principal.user_id,
        )
        if not session_row:
            raise MCPError(code=-32004, message="Media handle not found", http_status=404)
        if session_row.get("status") != "committed":
            raise invalid_params("Media handle is not in committed state")

        if session_row["draft_id"] != draft_id:
            raise invalid_params("media_handle does not belong to draft_id")

        owner = await conn.fetchval(
            """
            SELECT 1
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            FOR UPDATE
            """,
            draft_id,
            principal.user_email,
        )
        if not owner:
            raise MCPError(code=-32004, message="Draft not found", http_status=404)

        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_draft_media
            WHERE draft_id = $1
            """,
            draft_id,
        )
        total_count = int((counts or {}).get("total") or 0)
        video_count = int((counts or {}).get("videos") or 0)
        if total_count + 1 > settings.max_poster_media_files:
            raise invalid_params("Draft media limit reached")
        if (
            session_row.get("media_type") == "video"
            and video_count + 1 > settings.max_poster_video_files
        ):
            raise invalid_params("Draft video limit reached")

        sort_order = (
            args.sort_order
            if args.sort_order is not None
            else int(session_row.get("requested_sort_order") or total_count)
        )
        is_primary = (
            args.is_primary
            if args.is_primary is not None
            else bool(session_row.get("requested_is_primary"))
        )
        if is_primary:
            await conn.execute(
                """
                UPDATE poster_draft_media
                SET is_primary = FALSE, updated_at = NOW()
                WHERE draft_id = $1
                """,
                draft_id,
            )

        media_row = await conn.fetchrow(
            """
            INSERT INTO poster_draft_media (
                draft_id,
                media_type,
                storage_path,
                sort_order,
                is_primary,
                created_at,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, NOW(), NOW())
            RETURNING id, draft_id, media_type, storage_path, preview_path, sort_order, is_primary
            """,
            draft_id,
            session_row.get("media_type"),
            session_row.get("object_path"),
            sort_order,
            is_primary,
        )
        await conn.execute(
            """
            UPDATE mcp_upload_sessions
            SET status = 'attached',
                attached_at = NOW(),
                updated_at = NOW()
            WHERE id = $1
            """,
            session_id,
        )

    if not media_row:
        raise MCPError(code=-32603, message="Failed to attach media", http_status=500)
    payload = dict(media_row)
    payload["id"] = str(payload["id"])
    payload["draft_id"] = str(payload["draft_id"])
    payload["editor_url"] = build_draft_editor_url(args.draft_id)
    return {"media": payload, "editor_url": payload["editor_url"]}


async def drafts_save_handler(args: DraftSaveArgs, context: ToolContext) -> dict[str, Any]:
    """Persist draft state; explicitly reject publish intent."""

    principal = _require_principal(context)
    if args.publish:
        raise forbidden("Publish is not supported via MCP. Publish on the website.")

    draft_id = _parse_uuid(args.draft_id, "draft_id")
    updates = _draft_update_payload(args)
    row = await _update_draft_row(
        draft_id=draft_id,
        user_email=principal.user_email,
        updates=updates,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    return {"saved": True, "draft": draft, "editor_url": draft["editor_url"]}


async def links_open_handler(args: LinksOpenArgs, _context: ToolContext) -> dict[str, Any]:
    """Validate URL and return a safe navigable URL."""

    if args.url.startswith("/"):
        return {"url": to_absolute_url(args.url), "source": "relative"}

    try:
        safe_url = validate_url_safe(args.url)
    except URLValidationError as exc:
        raise invalid_params(str(exc)) from exc
    return {"url": safe_url, "source": "external"}
