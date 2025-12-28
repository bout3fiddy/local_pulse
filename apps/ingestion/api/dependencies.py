"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, authentication, etc.

Authentication uses Supabase JWT tokens verified via the Supabase client.
"""

import json
import logging
import os
from dataclasses import dataclass, field
from typing import Optional

from asyncpg import Pool
from fastapi import Header, HTTPException

from apps.ingestion.core.combined_processor import CombinedProcessor
from apps.ingestion.core.database import get_database_pool
from apps.shared.constants import BEARER_TOKEN_PARTS

logger = logging.getLogger(__name__)


@dataclass
class CombinedConfig:
    """
    Configuration for CombinedProcessor (Stage 1 ingestion).

    Uses field(default_factory=...) to defer os.getenv() evaluation until
    instantiation time, ensuring .env file is loaded before reading env vars.
    """

    database_url: str = field(default_factory=lambda: os.getenv("SUPABASE_DATABASE_URL", ""))
    vision_model: str = field(
        default_factory=lambda: os.getenv(
            "MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025"
        )
    )
    vision_api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY"))
    storage_dir: str = field(
        default_factory=lambda: os.getenv("POSTER_STORAGE_DIR", "storage/posters")
    )
    similarity_threshold: float = field(
        default_factory=lambda: float(os.getenv("SSCD_THRESHOLD", "0.90"))
    )
    batch_size: int = 40
    gcs_bucket: str = field(
        default_factory=lambda: os.getenv("GCS_BUCKET_NAME", "localpulse-posters")
    )


# Global database pool (initialized on startup)
_db_pool: Pool = None
_combined_processor: "CombinedProcessor" = None


async def init_app_state():
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    global _db_pool, _combined_processor

    logger.info("Initializing application state...")

    # Initialize database pool
    _db_pool = await get_database_pool()
    logger.info("✅ Database pool initialized")

    # Initialize combined processor (/upload endpoint)
    config = CombinedConfig()
    _combined_processor = CombinedProcessor(db_pool=_db_pool, config=config)
    logger.info("✅ Stage 1 processor initialized (SSCD dedupe + QR decode)")

    # Verify Supabase configuration
    try:
        from apps.shared.supabase_client import get_supabase_client, get_supabase_url

        url = get_supabase_url()
        _client = get_supabase_client()  # Initialize client to verify config
        logger.info(f"✅ Supabase client initialized for ingestion: {url}")
    except Exception as e:
        logger.error(f"❌ Failed to initialize Supabase client: {e}")


async def shutdown_app_state():
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    global _db_pool

    if _db_pool:
        await _db_pool.close()
        logger.info("✅ Database pool closed")


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    if _db_pool is None:
        raise HTTPException(status_code=503, detail="Database not connected")
    return _db_pool


async def get_combined_processor() -> CombinedProcessor:
    """Dependency injection for combined processor."""
    if _combined_processor is None:
        raise HTTPException(status_code=503, detail="Combined processor not initialized")
    return _combined_processor


class EmailWhitelistService:
    """
    Service for managing upload email whitelist.

    Loads allowed emails from environment variable or Secret Manager.
    Implements fail-secure: returns empty list on any error.
    """

    def __init__(self) -> None:
        self._cached_emails: list[str] | None = None

    def get_allowed_emails(self) -> list[str]:
        """
        Get list of allowed email addresses for upload access.

        SECURITY: Fail-secure behavior - returns empty list on any error,
        which causes authorization to deny all uploads.
        """
        if self._cached_emails is not None:
            return self._cached_emails

        self._cached_emails = self._load_emails()
        return self._cached_emails

    def _load_emails(self) -> list[str]:
        """Load emails from environment or Secret Manager."""
        emails_json = os.getenv("UPLOAD_ALLOWED_EMAILS")

        if not emails_json:
            emails_json = self._load_from_secret_manager()

        if not emails_json:
            logger.warning("⚠️  UPLOAD_ALLOWED_EMAILS not configured - uploads disabled")
            return []

        return self._parse_emails(emails_json)

    def _load_from_secret_manager(self) -> str | None:
        """Attempt to load emails from GCP Secret Manager."""
        try:
            from google.cloud import secretmanager

            client = secretmanager.SecretManagerServiceClient()
            project_id = (
                os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
            )
            secret_name = f"projects/{project_id}/secrets/UPLOAD_ALLOWED_EMAILS/versions/latest"
            response = client.access_secret_version(request={"name": secret_name})
            logger.info("✅ Loaded allowed emails from Secret Manager")
            return response.payload.data.decode("UTF-8")
        except Exception as e:
            logger.warning(f"⚠️  Could not load UPLOAD_ALLOWED_EMAILS from Secret Manager: {e}")
            return None

    def _parse_emails(self, emails_json: str) -> list[str]:
        """Parse emails from JSON array or comma-separated string."""
        try:
            emails = json.loads(emails_json)
            if isinstance(emails, list):
                return [email.lower().strip() for email in emails if email]
            logger.error("❌ UPLOAD_ALLOWED_EMAILS must be a JSON array or comma-separated list")
            return []
        except json.JSONDecodeError:
            cleaned = emails_json.strip().strip("[]")
            if "," in cleaned or "@" in cleaned:
                emails = [e.strip().lower() for e in cleaned.split(",") if e.strip() and "@" in e]
                if emails:
                    return emails
            logger.error("❌ Failed to parse UPLOAD_ALLOWED_EMAILS")
            return []

    def is_email_allowed(self, email: str) -> bool:
        """Check if an email is in the whitelist."""
        allowed = self.get_allowed_emails()
        return email.lower().strip() in allowed

    def clear_cache(self) -> None:
        """Clear cached emails (useful for testing)."""
        self._cached_emails = None


_email_whitelist_service = EmailWhitelistService()


def get_email_whitelist_service() -> EmailWhitelistService:
    """Dependency injection for EmailWhitelistService."""
    return _email_whitelist_service


async def authenticate_token(
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> str:
    """
    Authenticate Supabase JWT token and return verified email.

    This only performs authentication (who are you?), not authorization (what can you do?).

    @param authorization: Authorization header value
    @return: Verified user email address
    @raises HTTPException: If token is missing or invalid
    """
    if not authorization:
        logger.warning("❌ Missing Authorization header")
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    parts = authorization.split(" ")
    if len(parts) != BEARER_TOKEN_PARTS or parts[0].lower() != "bearer":
        logger.warning("❌ Invalid Authorization header format")
        raise HTTPException(
            status_code=401, detail="Invalid Authorization header format. Expected: Bearer <token>"
        )

    token = parts[1]

    try:
        from apps.shared.supabase_client import get_supabase_client

        supabase = get_supabase_client()
        response = supabase.auth.get_user(token)

        if not response.user:
            logger.warning("❌ Invalid or expired token")
            raise HTTPException(status_code=401, detail="Invalid or expired token")

        email = response.user.email
        if not email:
            logger.warning("❌ Token missing email claim")
            raise HTTPException(status_code=401, detail="Token missing email claim")

        return email.lower().strip()

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=401, detail="Invalid or expired token. Please sign in again."
        ) from e


def authorize_upload(
    email: str,
    whitelist_service: EmailWhitelistService | None = None,
) -> None:
    """
    Check if authenticated user is authorized to upload.

    @param email: Authenticated user's email
    @param whitelist_service: Optional service override for testing
    @raises HTTPException: If user is not authorized
    """
    if os.getenv("LOCAL_MODE") == "true":
        return

    service = whitelist_service or _email_whitelist_service
    allowed_emails = service.get_allowed_emails()

    if not allowed_emails:
        logger.error("❌ No allowed emails configured - denying all uploads")
        raise HTTPException(
            status_code=403, detail="Upload feature is not configured. Contact administrator."
        )

    if email not in allowed_emails:
        logger.warning("❌ Upload denied: email not in whitelist")
        raise HTTPException(
            status_code=403, detail="Your email is not authorized to upload posters."
        )


async def verify_upload_token(
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> str:
    """
    Verify Supabase JWT token and check upload authorization.

    Combines authentication and authorization for backwards compatibility.
    """
    email = await authenticate_token(authorization)
    authorize_upload(email)
    return email


verify_firebase_token = verify_upload_token
