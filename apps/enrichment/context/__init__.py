"""
Context Document Module

Provides tools for building and maintaining Context Documents -
the single source of truth for poster/event information.
"""

from apps.enrichment.context.context_document import (
    ContextDocumentBuilder,
    build_context_document
)

__all__ = [
    'ContextDocumentBuilder',
    'build_context_document'
]
