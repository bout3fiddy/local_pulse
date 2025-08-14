"""
API Package

This package contains the REST API endpoints for the Event Poster Processing system.
"""

from .v1.monitoring import router as monitoring_router

__all__ = ["monitoring_router"]
