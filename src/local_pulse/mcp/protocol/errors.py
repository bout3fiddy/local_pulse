"""MCP error types and JSON-RPC mappings."""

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
