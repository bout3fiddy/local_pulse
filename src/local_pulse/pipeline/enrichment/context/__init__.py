"""
Context Document Module

Provides tools for building and maintaining Context Documents -
the single source of truth for poster/event information.

Enrichment Section Formatters:
    - append_soundcloud_section: Append SoundCloud profile data to context document
    - append_google_places_section: Append venue lookup data to context document
"""

from local_pulse.pipeline.enrichment.context.context_document import (
    append_google_places_section,
    append_soundcloud_section,
    build_context_document,
    update_with_enrichment,
)

__all__ = [
    "build_context_document",
    "update_with_enrichment",
    "append_soundcloud_section",
    "append_google_places_section",
]
