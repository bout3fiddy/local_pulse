"""Shared database facade for cross-service event queries.

Re-exports the frontend ``Database`` singleton so that consumers like
MCP can depend on a stable ``local_pulse.backend`` surface rather than
importing directly from the ``public_runtime`` app-adapter package.
"""

from local_pulse.public_runtime.database import Database, db

__all__ = ["Database", "db"]
