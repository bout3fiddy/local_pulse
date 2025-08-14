"""
API Version 1

This package contains version 1 of the REST API endpoints.
"""

from .monitoring import router as monitoring_router

__all__ = ["monitoring_router"]
