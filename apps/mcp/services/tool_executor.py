"""Tool execution orchestration for MCP."""

from __future__ import annotations

import logging
from typing import Any

from apps.frontend.database import db as frontend_db
from apps.mcp.observability.audit_log import log_write_audit
from apps.mcp.protocol.errors import MCPError
from apps.mcp.security.tokens import authenticate_mcp_bearer_token
from apps.mcp.settings import get_mcp_settings
from apps.mcp.tools.registry import ToolContext, ToolDefinition, build_tool_registry

logger = logging.getLogger(__name__)


def _extract_object_ref(arguments: dict[str, Any]) -> str | None:
    for key in ("draft_id", "poster_id", "media_handle", "upload_handle", "url"):
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


class ToolExecutor:
    """Resolve, authorize, and execute registered tools."""

    def __init__(self) -> None:
        self._registry = build_tool_registry()

    def tool_specs(self) -> list[dict[str, Any]]:
        """Return tool definitions for tools/list."""

        return [definition.schema() for definition in self._registry.values()]

    def get_tool(self, name: str) -> ToolDefinition | None:
        """Lookup a tool definition by name."""

        return self._registry.get(name)

    async def execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        authorization: str | None,
    ) -> dict[str, Any]:
        """Validate args, enforce auth, and execute handler."""

        definition = self.get_tool(tool_name)
        if definition is None:
            raise MCPError(code=-32601, message=f"Unknown tool: {tool_name}", http_status=404)

        principal = None
        if definition.requires_write:
            pool = frontend_db.pool
            if pool is None:
                raise MCPError(code=-32603, message="Database unavailable", http_status=500)
            mcp_settings = get_mcp_settings()
            principal = await authenticate_mcp_bearer_token(
                pool=pool,
                authorization=authorization,
                required_scope=mcp_settings.write_scope,
            )

        parsed_args = definition.args_model.model_validate(arguments)
        context = ToolContext(authorization=authorization, principal=principal)
        object_ref = _extract_object_ref(arguments)
        if definition.requires_write and principal is not None:
            log_write_audit(
                principal=principal,
                tool_name=tool_name,
                object_ref=object_ref,
                outcome="attempt",
            )

        try:
            result = await definition.handler(parsed_args, context)
        except MCPError:
            if definition.requires_write and principal is not None:
                log_write_audit(
                    principal=principal,
                    tool_name=tool_name,
                    object_ref=object_ref,
                    outcome="error",
                )
            raise
        except Exception as exc:
            logger.exception("Unhandled tool error", exc_info=exc)
            if definition.requires_write and principal is not None:
                log_write_audit(
                    principal=principal,
                    tool_name=tool_name,
                    object_ref=object_ref,
                    outcome="error",
                    detail="unhandled_exception",
                )
            raise MCPError(code=-32603, message="Tool execution failed", http_status=500) from exc

        if definition.requires_write and principal is not None:
            log_write_audit(
                principal=principal,
                tool_name=tool_name,
                object_ref=object_ref,
                outcome="success",
            )
        return result
