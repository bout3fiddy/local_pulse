"""Shared event serialization facade.

Re-exports ``serialize_event_detail`` so MCP handlers can depend on a
stable ``local_pulse.backend`` surface.
"""

from local_pulse.public_runtime.services.serialization_service import serialize_event_detail

__all__ = ["serialize_event_detail"]
