"""Tool execution orchestration for MCP."""

from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import ValidationError

from local_pulse.mcp.observability.audit_log import log_write_audit
from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.security.tokens import MCPPrincipal, authenticate_mcp_bearer_token
from local_pulse.mcp.settings import get_mcp_settings
from local_pulse.mcp.tools.registry import ToolContext, ToolDefinition, build_tool_registry
from local_pulse.public_runtime.database import db as frontend_db

logger = logging.getLogger(__name__)

_MAX_LIST_PREVIEW_ITEMS = 5
_MAX_OBJECT_PREVIEW_KEYS = 8

_FIELD_ERROR_CODE_MAP = {
    "literal_error": "invalid_enum_value",
    "missing": "missing_required_field",
    "too_short": "invalid_length",
    "too_long": "invalid_length",
    "string_too_short": "invalid_length",
    "string_too_long": "invalid_length",
    "list_too_short": "invalid_length",
    "list_too_long": "invalid_length",
    "model_type": "invalid_type",
    "dict_type": "invalid_type",
    "list_type": "invalid_type",
    "string_type": "invalid_type",
    "int_type": "invalid_type",
    "float_type": "invalid_type",
    "bool_type": "invalid_type",
    "none_required": "invalid_type",
}


def _extract_object_ref(arguments: dict[str, Any]) -> str | None:
    for key in ("run_id", "draft_id", "poster_id", "media_handle", "upload_handle", "url"):
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _format_error_path(loc: tuple[Any, ...]) -> str:
    if not loc:
        return "<root>"
    parts: list[str] = []
    for item in loc:
        if isinstance(item, int):
            if not parts:
                parts.append(f"[{item}]")
            else:
                parts[-1] = f"{parts[-1]}[{item}]"
            continue
        text = str(item)
        parts.append(text if not parts else f".{text}")
    return "".join(parts)


def _normalize_received(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, list):
        if len(value) > _MAX_LIST_PREVIEW_ITEMS:
            return f"<list len={len(value)}>"
        return value
    if isinstance(value, dict):
        keys = list(value.keys())
        if len(keys) > _MAX_OBJECT_PREVIEW_KEYS:
            preview = ", ".join([str(key) for key in keys[:_MAX_OBJECT_PREVIEW_KEYS]])
            return f"<object keys=[{preview}, ...]>"
        return value
    return str(value)


def _extract_expected(ctx: dict[str, Any]) -> list[str] | str | None:
    expected = ctx.get("expected")
    if not expected:
        return None
    if isinstance(expected, str):
        literal_values = re.findall(r"'([^']+)'", expected)
        if literal_values:
            return literal_values
        return expected
    return str(expected)


def _validation_error_code(error_type: str) -> str:
    return _FIELD_ERROR_CODE_MAP.get(error_type, "invalid_value")


def _build_validation_errors(exc: ValidationError) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for error in exc.errors():
        error_type = str(error.get("type") or "")
        context = error.get("ctx")
        ctx = context if isinstance(context, dict) else {}
        details.append(
            {
                "code": _validation_error_code(error_type),
                "field": _format_error_path(tuple(error.get("loc") or ())),
                "message": str(error.get("msg") or "Invalid value"),
                "expected": _extract_expected(ctx),
                "received": _normalize_received(error.get("input")),
                "pydantic_type": error_type,
            }
        )
    return details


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

    def _resolve_definition(self, tool_name: str) -> ToolDefinition:
        definition = self.get_tool(tool_name)
        if definition is None:
            raise MCPError(code=-32601, message=f"Unknown tool: {tool_name}", http_status=404)
        return definition

    async def _resolve_write_principal(
        self,
        *,
        definition: ToolDefinition,
        authorization: str | None,
    ) -> MCPPrincipal | None:
        if not definition.requires_write:
            return None

        pool = frontend_db.pool
        if pool is None:
            raise MCPError(code=-32603, message="Database unavailable", http_status=500)

        mcp_settings = get_mcp_settings()
        return await authenticate_mcp_bearer_token(
            pool=pool,
            authorization=authorization,
            required_scope=mcp_settings.write_scope,
        )

    def _parse_arguments(
        self,
        *,
        definition: ToolDefinition,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> Any:
        try:
            return definition.args_model.model_validate(arguments)
        except ValidationError as exc:
            validation_errors = _build_validation_errors(exc)
            raise MCPError(
                code=-32602,
                message="Invalid tool arguments",
                http_status=400,
                data={
                    "error_code": "invalid_tool_arguments",
                    "tool_name": tool_name,
                    "validation_errors": validation_errors,
                },
            ) from exc

    @staticmethod
    def _build_context(
        *,
        authorization: str | None,
        principal: MCPPrincipal | None,
    ) -> ToolContext:
        return ToolContext(authorization=authorization, principal=principal)

    @staticmethod
    def _log_write_audit(
        *,
        definition: ToolDefinition,
        principal: MCPPrincipal | None,
        tool_name: str,
        object_ref: str | None,
        outcome: str,
        detail: str | None = None,
    ) -> None:
        if not definition.requires_write or principal is None:
            return
        log_write_audit(
            principal=principal,
            tool_name=tool_name,
            object_ref=object_ref,
            outcome=outcome,
            detail=detail,
        )

    async def execute(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        authorization: str | None,
    ) -> dict[str, Any]:
        """Validate args, enforce auth, and execute handler."""

        definition = self._resolve_definition(tool_name)
        principal = await self._resolve_write_principal(
            definition=definition,
            authorization=authorization,
        )
        parsed_args = self._parse_arguments(
            definition=definition,
            tool_name=tool_name,
            arguments=arguments,
        )
        context = self._build_context(
            authorization=authorization,
            principal=principal,
        )
        object_ref = _extract_object_ref(arguments)
        self._log_write_audit(
            definition=definition,
            principal=principal,
            tool_name=tool_name,
            object_ref=object_ref,
            outcome="attempt",
        )

        try:
            result = await definition.handler(parsed_args, context)
        except MCPError:
            self._log_write_audit(
                definition=definition,
                principal=principal,
                tool_name=tool_name,
                object_ref=object_ref,
                outcome="error",
            )
            raise
        except Exception as exc:
            logger.exception("Unhandled tool error", exc_info=exc)
            self._log_write_audit(
                definition=definition,
                principal=principal,
                tool_name=tool_name,
                object_ref=object_ref,
                outcome="error",
                detail="unhandled_exception",
            )
            raise MCPError(code=-32603, message="Tool execution failed", http_status=500) from exc

        self._log_write_audit(
            definition=definition,
            principal=principal,
            tool_name=tool_name,
            object_ref=object_ref,
            outcome="success",
        )
        return result
