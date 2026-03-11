"""Capabilities handler for the public read-only MCP surface."""

from typing import Any

from local_pulse.backend.url_service import to_absolute_url
from local_pulse.mcp.services.ingest_policy import INGEST_DIRECTIVES_VERSION
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import CapabilitiesGetArgs


async def capabilities_get_handler(
    _args: CapabilitiesGetArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return static capabilities metadata."""

    tools = [
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.links.open",
    ]
    return {
        "version": "v1",
        "mode": "read_only",
        "tools": tools,
        "links": {
            "onboarding_url": to_absolute_url("/mcp-api"),
            "website_url": to_absolute_url("/"),
        },
        "ingest_directives_version": INGEST_DIRECTIVES_VERSION,
        "submit_events_note": (
            "MCP is read-only. Use the `lp` CLI for authenticated event submission and run-status polling."
        ),
    }
