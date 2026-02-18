"""MCP HTTP transport routes."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Header, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from apps.mcp.protocol.errors import MCPError, invalid_params, method_not_found
from apps.mcp.protocol.models import JsonRpcRequest, ToolCallParams
from apps.mcp.services.tool_executor import ToolExecutor
from apps.mcp.settings import get_mcp_settings

logger = logging.getLogger(__name__)

router = APIRouter()
executor = ToolExecutor()


def _jsonrpc_result(*, request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _jsonrpc_error(*, request_id: Any, error: MCPError) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": error.to_error_payload()}


@router.get("/health")
async def health() -> dict[str, str]:
    """Health endpoint for probes."""

    return {"service": "mcp", "status": "ok"}


@router.get("/")
async def root() -> dict[str, str]:
    """Root endpoint with basic service metadata."""

    mcp_settings = get_mcp_settings()
    return {
        "service": mcp_settings.server_name,
        "version": mcp_settings.server_version,
        "transport": "streamable_http",
    }


@router.get("/mcp")
async def mcp_transport_info() -> dict[str, Any]:
    """Non-RPC MCP endpoint metadata."""

    mcp_settings = get_mcp_settings()
    return {
        "jsonrpc": "2.0",
        "name": mcp_settings.server_name,
        "version": mcp_settings.server_version,
        "protocol_version": mcp_settings.protocol_version,
        "methods": ["initialize", "tools/list", "tools/call"],
    }


@router.post("/mcp")
async def mcp_transport(
    payload: JsonRpcRequest,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> Response:
    """JSON-RPC endpoint implementing streamable HTTP request/response behavior."""

    request_id = payload.id
    try:
        if payload.jsonrpc != "2.0":
            raise invalid_params("jsonrpc must be '2.0'")

        if payload.method in {"initialized", "notifications/initialized"}:
            return Response(status_code=202)
        if payload.method.startswith("notifications/"):
            return Response(status_code=202)

        mcp_settings = get_mcp_settings()
        if payload.method == "initialize":
            result = {
                "protocolVersion": mcp_settings.protocol_version,
                "serverInfo": {
                    "name": mcp_settings.server_name,
                    "version": mcp_settings.server_version,
                },
                "capabilities": {
                    "tools": {"listChanged": False},
                },
            }
            return JSONResponse(_jsonrpc_result(request_id=request_id, result=result))

        if payload.method == "ping":
            return JSONResponse(_jsonrpc_result(request_id=request_id, result={}))

        if payload.method == "tools/list":
            return JSONResponse(
                _jsonrpc_result(
                    request_id=request_id,
                    result={"tools": executor.tool_specs()},
                )
            )

        if payload.method == "tools/call":
            params = ToolCallParams.model_validate(payload.params or {})
            tool_result = await executor.execute(
                tool_name=params.name,
                arguments=params.arguments,
                authorization=authorization,
            )
            result = {
                "structuredContent": tool_result,
                "content": [{"type": "text", "text": "ok"}],
                "isError": False,
            }
            return JSONResponse(_jsonrpc_result(request_id=request_id, result=result))

        raise method_not_found(f"Unknown method: {payload.method}")
    except ValidationError as exc:
        error = invalid_params(str(exc))
        return JSONResponse(
            _jsonrpc_error(request_id=request_id, error=error),
            status_code=error.http_status,
        )
    except MCPError as exc:
        return JSONResponse(
            _jsonrpc_error(request_id=request_id, error=exc),
            status_code=exc.http_status,
        )
    except Exception as exc:  # pragma: no cover - defensive safeguard
        logger.exception("Unhandled MCP transport error", exc_info=exc)
        error = MCPError(code=-32603, message="Internal server error", http_status=500)
        return JSONResponse(
            _jsonrpc_error(request_id=request_id, error=error),
            status_code=error.http_status,
        )
