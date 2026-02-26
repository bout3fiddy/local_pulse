"""Capabilities handler for Local Pulse MCP tools."""

from __future__ import annotations

from typing import Any

from local_pulse.mcp.services.tool_handlers import (
    INGEST_DIRECTIVES_FIRST_CALL,
    INGEST_DIRECTIVES_VERSION,
    _ingest_done_criteria,
    _recommended_ingest_sequence,
)
from local_pulse.mcp.settings import get_mcp_settings
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import RESEARCH_PAYLOAD_SCHEMA_VERSION, CapabilitiesGetArgs
from local_pulse.public_runtime.services.seo_url_service import to_absolute_url


async def capabilities_get_handler(
    _args: CapabilitiesGetArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return static capabilities metadata."""

    mcp_settings = get_mcp_settings()
    write_tools = [
        "lp.drafts.list",
        "lp.drafts.get",
        "lp.drafts.create_from_input",
        "lp.drafts.update",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.drafts.save",
        "lp.ingest.validate_vision_result",
        "lp.ingest.validate_apply_request",
        "lp.ingest.apply_draft",
        "lp.ingest.get_run_status",
    ]
    read_tools = [
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.links.open",
    ]
    return {
        "version": "v1",
        "read_tools": read_tools,
        "write_tools": write_tools,
        "auth": {
            "write_scope": mcp_settings.write_scope,
            "token_ttl_days": mcp_settings.token_ttl_days,
            "max_active_tokens_per_user": mcp_settings.max_active_tokens_per_user,
        },
        "links": {
            "onboarding_url": to_absolute_url("/mcp-api"),
            "website_url": to_absolute_url("/"),
        },
        "ingest_bootstrap": {
            "required_first_call": INGEST_DIRECTIVES_FIRST_CALL,
            "recommended_sequence": _recommended_ingest_sequence(),
            "done_criteria": _ingest_done_criteria(),
            "directives_version": INGEST_DIRECTIVES_VERSION,
            "research_payload_schema_version": RESEARCH_PAYLOAD_SCHEMA_VERSION,
            "prompt_receipts_required": True,
        },
    }
