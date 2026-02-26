"""Shared payload helpers for MCP draft mutation handlers."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from local_pulse.mcp.tools.schemas import DraftSaveArgs, DraftUpdateArgs


def build_draft_update_payload(
    args: DraftUpdateArgs | DraftSaveArgs,
    *,
    validate_status: Callable[[str], None],
) -> dict[str, Any]:
    """Build mutable draft update payload from API args."""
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
        validate_status(args.status)
        updates["status"] = args.status
    if getattr(args, "error_message", None) is not None:
        updates["error_message"] = args.error_message
    if getattr(args, "metadata", None) is not None:
        updates["metadata"] = json.dumps(args.metadata)
    return updates
