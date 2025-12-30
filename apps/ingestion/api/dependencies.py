"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, authentication, etc.

This module re-exports from focused modules for backward compatibility:
- auth.py: Authentication and authorization
- config.py: Configuration dataclasses
- email_whitelist.py: Email whitelist service
- state.py: App state management

Authentication uses Supabase JWT tokens verified via the Supabase client.
"""

# Re-export CombinedConfig from config module
# Re-export auth functions
from apps.ingestion.api.auth import (
    authenticate_token,
    authorize_upload,
    get_email_whitelist_service,
    verify_firebase_token,
    verify_upload_token,
)
from apps.ingestion.api.config import CombinedConfig

# Re-export EmailWhitelistService from email_whitelist module
from apps.ingestion.api.email_whitelist import EmailWhitelistService

# Re-export state management functions
from apps.ingestion.api.state import (
    get_combined_processor,
    get_db_pool,
    init_app_state,
    shutdown_app_state,
)

# Re-export database utilities for backward compatibility
from apps.ingestion.core.database import get_database_pool

# Public API - all exports for backward compatibility
__all__ = [
    # Config
    "CombinedConfig",
    # Email whitelist
    "EmailWhitelistService",
    "get_email_whitelist_service",
    # Auth
    "authenticate_token",
    "authorize_upload",
    "verify_upload_token",
    "verify_firebase_token",
    # State
    "init_app_state",
    "shutdown_app_state",
    "get_db_pool",
    "get_combined_processor",
    # Database (re-export for backward compatibility)
    "get_database_pool",
]
