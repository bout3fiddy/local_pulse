"""Shared preconditions, parse utilities, and serialization for MCP tool handlers."""

import json
import mimetypes
from typing import Any
from uuid import UUID

from local_pulse.mcp.protocol.errors import MCPError, invalid_params
from local_pulse.mcp.security.tokens import MCPPrincipal
from local_pulse.mcp.services.url_builder import build_draft_editor_url
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.public_runtime.database import db as frontend_db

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


def _parse_handle(handle: str, prefix: str) -> UUID:
    marker = f"{prefix}_"
    if not handle.startswith(marker):
        raise invalid_params(f"{prefix} handle format is invalid")
    raw = handle[len(marker) :]
    return _parse_uuid(raw, "handle")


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
    for key in ("content_type", "mimetype"):
        mime = storage_info.get(key)
        if isinstance(mime, str) and mime.strip():
            return mime
    metadata = storage_info.get("metadata")
    if isinstance(metadata, dict):
        for key in ("content_type", "mimetype"):
            metadata_mime = metadata.get(key)
            if isinstance(metadata_mime, str) and metadata_mime.strip():
                return metadata_mime
    return None
