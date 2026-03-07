"""Draft CRUD handlers for MCP."""

import json
from typing import Any
from uuid import UUID

from local_pulse.mcp.protocol.errors import MCPError, forbidden, invalid_params
from local_pulse.mcp.repositories.draft_repository import compute_draft_publishability
from local_pulse.mcp.services._handler_helpers import (
    DRAFT_RETURN_COLUMNS,
    _fetch_draft_for_owner,
    _parse_uuid,
    _require_pool,
    _require_principal,
    _serialize_draft_row,
)
from local_pulse.mcp.services.draft_payload_helpers import build_draft_update_payload
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import (
    DraftCreateArgs,
    DraftGetArgs,
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
)
from local_pulse.shared.status_constants import DRAFTS_PAGE_LIMIT


def _draft_compact(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": draft["id"],
        "status": draft.get("status"),
        "location_hint": draft.get("location_hint"),
        "updated_at": draft.get("updated_at"),
        "editor_url": draft["editor_url"],
    }


def _ensure_client_writable_status(status: str | None) -> None:
    if status == "ready":
        raise forbidden("Draft status 'ready' is server-managed and cannot be set by MCP clients.")


def _draft_update_payload(args: DraftUpdateArgs | DraftSaveArgs) -> dict[str, Any]:
    return build_draft_update_payload(
        args,
        validate_status=_ensure_client_writable_status,
    )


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


async def drafts_get_handler(args: DraftGetArgs, context: ToolContext) -> dict[str, Any]:
    """Fetch detailed draft payload with computed review-readiness fields."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    readiness = await compute_draft_publishability(
        draft_id=draft_id,
        draft_payload=draft,
        user_email=principal.user_email,
    )
    return {
        "draft": draft,
        "editor_url": draft["editor_url"],
        "ready_for_review": readiness["ready_for_review"],
        "publish_ready": readiness["publish_ready"],
        "blocking_reason": readiness["blocking_reason"],
        "blockers": readiness["blockers"],
        "poster_id": readiness["poster_id"],
        "has_primary_media": readiness["has_primary_media"],
        "owner_review_url": readiness["owner_review_url"],
    }


async def drafts_create_from_input_handler(
    args: DraftCreateArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create draft for authenticated principal."""

    principal = _require_principal(context)
    _ensure_client_writable_status(args.status)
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
