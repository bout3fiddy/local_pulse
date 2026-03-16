"""
Context Document Module

Provides tools for building and maintaining Context Documents -
the single source of truth for poster/event information.

Enrichment Section Formatters:
    - append_soundcloud_section: Append SoundCloud profile data to context document
    - append_google_places_section: Append venue lookup data to context document
    - append_enrichment_sections: Batch append multiple enrichment sources
"""

from local_pulse.pipeline.enrichment.context.context_document import (
    ContextDocumentBuilder,
    append_enrichment_sections,
    append_google_places_section,
    append_soundcloud_section,
    build_context_document,
)

__all__ = [
    "ContextDocumentBuilder",
    "build_context_document",
    "append_soundcloud_section",
    "append_google_places_section",
    "append_enrichment_sections",
]
