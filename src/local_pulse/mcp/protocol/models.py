"""MCP protocol envelope models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

JsonRpcId = str | int | None


class JsonRpcRequest(BaseModel):
    """Inbound JSON-RPC request payload."""

    model_config = ConfigDict(extra="allow")

    jsonrpc: str = Field(default="2.0")
    id: JsonRpcId = None
    method: str
    params: dict[str, Any] | None = None


class JsonRpcErrorPayload(BaseModel):
    """JSON-RPC error payload."""

    code: int
    message: str
    data: dict[str, Any] | None = None


class ToolCallParams(BaseModel):
    """Parameters for tools/call."""

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
