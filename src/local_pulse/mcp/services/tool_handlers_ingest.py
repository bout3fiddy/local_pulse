"""Read-only ingest handlers for MCP."""

from typing import Any

from local_pulse.backend.url_service import to_absolute_url
from local_pulse.mcp.services.ingest_policy import cached_ingest_directives_payload
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import IngestGetDirectivesArgs


async def ingest_get_directives_handler(
    _args: IngestGetDirectivesArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return versioned ingest directives for external callers."""

    payload = dict(cached_ingest_directives_payload())
    payload["links"] = {
        "onboarding_url": to_absolute_url("/mcp-api"),
        "website_url": to_absolute_url("/"),
    }
    return payload
