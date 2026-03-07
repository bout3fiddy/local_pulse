"""Shared URL construction facade.

Re-exports SEO URL helpers so MCP and other consumers can build
canonical event and site URLs without importing from ``public_runtime``.
"""

from local_pulse.public_runtime.services.seo_url_service import (
    build_event_path_from_detail,
    build_event_path_from_search_blob,
    to_absolute_url,
)

__all__ = [
    "build_event_path_from_detail",
    "build_event_path_from_search_blob",
    "to_absolute_url",
]
