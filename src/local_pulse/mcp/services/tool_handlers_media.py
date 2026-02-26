"""Media upload and attachment handlers for MCP."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from local_pulse.mcp.protocol.errors import MCPError, invalid_params
from local_pulse.mcp.services.tool_handlers import (
    _build_storage_suffix,
    _extract_storage_mime,
    _extract_storage_size,
    _parse_handle,
    _parse_uuid,
    _require_pool,
    _require_principal,
)
from local_pulse.mcp.services.url_builder import build_draft_editor_url
from local_pulse.mcp.settings import get_mcp_settings
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import (
    DraftAttachMediaArgs,
    MediaCommitUploadArgs,
    MediaCreateUploadSessionArgs,
)
from local_pulse.shared.settings import settings
from local_pulse.shared.supabase_client import (
    create_signed_upload_storage_url,
    get_storage_object_info,
)


async def _assert_draft_owner(
    *,
    conn: Any,
    draft_id: Any,
    user_email: str,
    for_update: bool = False,
) -> None:
    lock_clause = " FOR UPDATE" if for_update else ""
    owner = await conn.fetchval(
        f"""
        SELECT 1
        FROM poster_drafts
        WHERE id = $1
          AND user_email = $2
        LIMIT 1{lock_clause}
        """,
        draft_id,
        user_email,
    )
    if not owner:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)


async def _assert_draft_media_capacity(
    *,
    conn: Any,
    draft_id: Any,
    incoming_media_type: str,
) -> tuple[int, int]:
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
    if incoming_media_type == "video" and video_count + 1 > settings.max_poster_video_files:
        raise invalid_params("Draft video limit reached")
    return total_count, video_count


async def _fetch_upload_session_for_user(
    *,
    conn: Any,
    session_id: Any,
    user_id: str,
    for_update: bool = False,
    not_found_message: str,
) -> Any:
    lock_clause = " FOR UPDATE" if for_update else ""
    row = await conn.fetchrow(
        f"""
        SELECT *
        FROM mcp_upload_sessions
        WHERE id = $1
          AND user_id = $2
        LIMIT 1{lock_clause}
        """,
        session_id,
        user_id,
    )
    if not row:
        raise MCPError(code=-32004, message=not_found_message, http_status=404)
    return row


async def media_create_upload_session_handler(
    args: MediaCreateUploadSessionArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create a signed upload session bound to a draft owner."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    pool = _require_pool()

    async with pool.acquire() as conn:
        await _assert_draft_owner(
            conn=conn,
            draft_id=draft_id,
            user_email=principal.user_email,
        )
        await _assert_draft_media_capacity(
            conn=conn,
            draft_id=draft_id,
            incoming_media_type=args.media_type,
        )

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


async def media_commit_upload_handler(
    args: MediaCommitUploadArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate and mark upload session as committed."""

    principal = _require_principal(context)
    session_id = _parse_handle(args.upload_handle, "lp_upload")
    pool = _require_pool()

    async with pool.acquire() as conn:
        row = await _fetch_upload_session_for_user(
            conn=conn,
            session_id=session_id,
            user_id=principal.user_id,
            not_found_message="Upload session not found",
        )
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
        session_row = await _fetch_upload_session_for_user(
            conn=conn,
            session_id=session_id,
            user_id=principal.user_id,
            for_update=True,
            not_found_message="Media handle not found",
        )
        if session_row.get("status") != "committed":
            raise invalid_params("Media handle is not in committed state")

        if session_row["draft_id"] != draft_id:
            raise invalid_params("media_handle does not belong to draft_id")

        await _assert_draft_owner(
            conn=conn,
            draft_id=draft_id,
            user_email=principal.user_email,
            for_update=True,
        )
        total_count, _ = await _assert_draft_media_capacity(
            conn=conn,
            draft_id=draft_id,
            incoming_media_type=str(session_row.get("media_type") or "image"),
        )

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
