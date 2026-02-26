"""Thin draft-handler re-exports to keep a single canonical implementation."""

from local_pulse.mcp.services.tool_handlers import (
    drafts_create_from_input_handler,
    drafts_get_handler,
    drafts_list_handler,
    drafts_save_handler,
    drafts_update_handler,
)

__all__ = [
    "drafts_list_handler",
    "drafts_get_handler",
    "drafts_create_from_input_handler",
    "drafts_update_handler",
    "drafts_save_handler",
]
