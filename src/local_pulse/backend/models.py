"""Shared domain model re-exports for cross-service consumption.

Re-exports ``EventDetail`` and ``EventSummary`` so MCP and other
consumers use a stable ``local_pulse.backend`` surface.
"""

from local_pulse.public_runtime.models import EventDetail, EventSummary

__all__ = ["EventDetail", "EventSummary"]
