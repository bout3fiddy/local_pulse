"""
Context Document Module

Provides tools for building and maintaining Context Documents -
the single source of truth for poster/event information.
"""

from local_pulse.pipeline.enrichment.context.context_document import (
    build_context_document,
)

__all__ = [
    "build_context_document",
]
