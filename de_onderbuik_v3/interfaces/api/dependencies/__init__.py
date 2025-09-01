"""
API dependencies for dependency injection.

This module provides factory functions for creating
and managing dependencies used across API routes.
"""

from .graph_factory import get_ingestion_graph, get_settings

__all__ = [
    "get_ingestion_graph",
    "get_settings",
]
