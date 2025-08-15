"""
External API Services

This package previously contained direct API clients, but has been refactored
to use abstracted AI providers through Portkey for vendor independence.

All AI operations now go through the unified provider interfaces in app.providers.
"""

# This module is kept for backwards compatibility but is now empty
# All AI services are accessed through app.providers abstraction layer

__all__ = []
