"""Audit logging for MCP write tools."""

from __future__ import annotations

import json
import logging
from typing import Any

from local_pulse.mcp.security.tokens import MCPPrincipal

logger = logging.getLogger(__name__)


def log_write_audit(
    *,
    principal: MCPPrincipal,
    tool_name: str,
    object_ref: str | None,
    outcome: str,
    detail: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Emit a structured write-audit event without sensitive fields."""

    payload: dict[str, Any] = {
        "event": "mcp_write_audit",
        "tool": tool_name,
        "user_id": principal.user_id,
        "token_id": principal.token_id,
        "scope": principal.scope,
        "object_ref": object_ref,
        "outcome": outcome,
        "detail": detail,
    }
    if extra:
        payload["extra"] = extra
    logger.info("mcp_write_audit %s", json.dumps(payload, sort_keys=True))
