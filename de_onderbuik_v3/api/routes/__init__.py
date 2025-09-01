"""
API route modules.

This package contains all API route definitions for the application.
"""

from .ingestion import router as ingestion_router

__all__ = [
    "ingestion_router",
]
