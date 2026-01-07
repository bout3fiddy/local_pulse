"""
Shared Error Messages

Purpose:
    Centralized error message constants used across services.

@summary: Shared error message constants for DRY compliance
"""


class AuthErrorMessages:
    """Error messages for authentication and authorization."""

    MISSING_AUTH_HEADER = "Missing Authorization header"
    INVALID_AUTH_FORMAT = "Invalid Authorization header format. Expected: Bearer <token>"
    INVALID_OR_EXPIRED_TOKEN = "Invalid or expired token"  # nosec B105
    TOKEN_MISSING_EMAIL = "Token missing email claim"  # nosec B105
    TOKEN_EXPIRED_SIGN_IN = "Invalid or expired token. Please sign in again."  # nosec B105
    UPLOAD_NOT_CONFIGURED = "Upload feature is not configured. Contact administrator."
    UPLOAD_LIMIT_REACHED = "Upload limit reached. Please contact support if you need more capacity."


class StateErrorMessages:
    """Error messages for application state management."""

    DB_NOT_CONNECTED = "Database not connected"
    COMBINED_PROCESSOR_NOT_INITIALIZED = "Combined processor not initialized"
