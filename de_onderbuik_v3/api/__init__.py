"""
API layer for De Onderbuik v3.

This module provides REST API endpoints for ingestion,
querying, and management operations.
"""

from .routes import ingestion, ui, htmx, sse, jobs, fonts_local

__all__ = [
    "ingestion",
    "ui",
    "htmx",
    "sse",
    "jobs",
    "fonts_local",
]
