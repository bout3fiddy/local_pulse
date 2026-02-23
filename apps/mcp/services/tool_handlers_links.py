"""Link validation handler for MCP."""

from __future__ import annotations

from typing import Any

from apps.frontend.services.seo_url_service import to_absolute_url
from apps.mcp.protocol.errors import invalid_params
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import LinksOpenArgs
from apps.shared.url_validator import URLValidationError, validate_url_safe


async def links_open_handler(args: LinksOpenArgs, _context: ToolContext) -> dict[str, Any]:
    """Validate URL and return a safe navigable URL."""

    if args.url.startswith("/"):
        return {"url": to_absolute_url(args.url), "source": "relative"}

    try:
        safe_url = validate_url_safe(args.url)
    except URLValidationError as exc:
        raise invalid_params(str(exc)) from exc
    return {"url": safe_url, "source": "external"}
