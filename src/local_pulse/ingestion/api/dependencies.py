"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, authentication, etc.

This module re-exports from focused modules for backward compatibility:
- auth.py: Authentication and authorization
- config.py: Configuration dataclasses
- state.py: App state management

Authentication uses Supabase JWT tokens verified via the Supabase client.
"""

# Re-export CombinedConfig from config module
# Re-export auth functions
from local_pulse.ingestion.api.auth import (
    authenticate_token,
    authorize_upload,
)
from local_pulse.ingestion.api.config import CombinedConfig

# Re-export state management functions
from local_pulse.ingestion.api.state import (
    get_combined_processor,
    get_db_pool,
    init_app_state,
    shutdown_app_state,
)

# Re-export database utilities for backward compatibility
from local_pulse.ingestion.core.database import get_database_pool

# Public API - all exports for backward compatibility
__all__ = [
    # Config
    "CombinedConfig",
    # Auth
    "authenticate_token",
    "authorize_upload",
    # State
    "init_app_state",
    "shutdown_app_state",
    "get_db_pool",
    "get_combined_processor",
    # Database
    "get_database_pool",
]
