"""MCP error types and JSON-RPC mappings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class MCPError(Exception):
    """Structured MCP error that can be translated to JSON-RPC."""

    code: int
    message: str
    http_status: int = 400
    data: dict[str, Any] | None = None

    def to_error_payload(self) -> dict[str, Any]:
        """Return JSON-RPC compatible error payload."""
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.data:
            payload["data"] = self.data
        return payload


def invalid_params(message: str) -> MCPError:
    """Build invalid-params error."""

    return MCPError(code=-32602, message=message, http_status=400)


def method_not_found(message: str) -> MCPError:
    """Build method-not-found error."""

    return MCPError(code=-32601, message=message, http_status=404)


def auth_required(message: str = "Authentication required for this tool") -> MCPError:
    """Build auth-required error."""

    return MCPError(code=-32001, message=message, http_status=401)


def forbidden(message: str = "Forbidden") -> MCPError:
    """Build forbidden error."""

    return MCPError(code=-32003, message=message, http_status=403)


def internal_error(message: str = "Internal server error") -> MCPError:
    """Build generic internal error."""

    return MCPError(code=-32603, message=message, http_status=500)
