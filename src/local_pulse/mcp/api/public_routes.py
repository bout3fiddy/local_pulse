"""Public MCP transport routes for the unified frontend runtime."""

from typing import Any

from fastapi import APIRouter, Response

from local_pulse.mcp.api.routes import mcp_transport, mcp_transport_info
from local_pulse.mcp.protocol.models import JsonRpcRequest

router = APIRouter()


@router.get("/mcp")
async def unified_mcp_transport_info() -> dict[str, Any]:
    return await mcp_transport_info()


@router.post("/mcp")
async def unified_mcp_transport(payload: JsonRpcRequest) -> Response:
    return await mcp_transport(payload=payload)


@router.get("/mcp/health")
async def unified_mcp_health() -> dict[str, str]:
    return {"service": "mcp", "status": "ok"}
