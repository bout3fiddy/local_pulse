"""Link validation handler for MCP."""

from __future__ import annotations

from typing import Any

from local_pulse.mcp.protocol.errors import invalid_params
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import LinksOpenArgs
from local_pulse.public_runtime.services.seo_url_service import to_absolute_url
from local_pulse.shared.url_validator import URLValidationError, validate_url_safe


async def links_open_handler(args: LinksOpenArgs, _context: ToolContext) -> dict[str, Any]:
    """Validate URL and return a safe navigable URL."""

    if args.url.startswith("/"):
        return {"url": to_absolute_url(args.url), "source": "relative"}

    try:
        safe_url = validate_url_safe(args.url)
    except URLValidationError as exc:
        raise invalid_params(str(exc)) from exc
    return {"url": safe_url, "source": "external"}
