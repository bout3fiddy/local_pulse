"""Public MCP transport routes for the unified frontend runtime."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Header, Response

from local_pulse.mcp.api.routes import mcp_transport, mcp_transport_info
from local_pulse.mcp.protocol.models import JsonRpcRequest

router = APIRouter()


@router.get("/mcp")
async def unified_mcp_transport_info() -> dict[str, Any]:
    """Expose MCP transport metadata on the unified public runtime."""

    return await mcp_transport_info()


@router.post("/mcp")
async def unified_mcp_transport(
    payload: JsonRpcRequest,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> Response:
    """Expose MCP JSON-RPC transport on the unified public runtime."""

    return await mcp_transport(payload=payload, authorization=authorization)


@router.get("/mcp/health")
async def unified_mcp_health() -> dict[str, str]:
    """MCP-specific health endpoint under unified runtime."""

    return {"service": "mcp", "status": "ok"}
