"""Draft handlers for MCP."""

from __future__ import annotations

import json
from typing import Any

from apps.mcp.protocol.errors import MCPError, forbidden, invalid_params
from apps.mcp.services.tool_handlers import (
    DRAFT_RETURN_COLUMNS,
    _compute_draft_publishability,
    _ensure_client_writable_status,
    _fetch_draft_for_owner,
    _parse_uuid,
    _require_pool,
    _require_principal,
    _serialize_draft_row,
    _update_draft_row,
)
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import (
    DraftCreateArgs,
    DraftGetArgs,
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
)
from apps.shared.constants import DRAFTS_PAGE_LIMIT


def _draft_compact(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": draft["id"],
        "status": draft.get("status"),
        "location_hint": draft.get("location_hint"),
        "updated_at": draft.get("updated_at"),
        "editor_url": draft["editor_url"],
    }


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
        _ensure_client_writable_status(args.status)
        updates["status"] = args.status
    if getattr(args, "error_message", None) is not None:
        updates["error_message"] = args.error_message
    if getattr(args, "metadata", None) is not None:
        updates["metadata"] = json.dumps(args.metadata)
    return updates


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
    readiness = await _compute_draft_publishability(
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
