"""
FastAPI Dependencies

Purpose:
    Dependency injection for database pool, ingestion pipeline, authentication, etc.
"""

import json
import logging
import os
from typing import AsyncGenerator, List, Optional

from asyncpg import Pool
from fastapi import Depends, Header, HTTPException

from apps.ingestion.core.database import get_database_pool
from apps.ingestion.core.pipeline import PosterIngestionPipeline
from apps.ingestion.core.combined_processor import CombinedProcessor
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class CombinedConfig:
    """
    Configuration for CombinedProcessor (Stage 1 ingestion).
    
    Uses field(default_factory=...) to defer os.getenv() evaluation until
    instantiation time, ensuring .env file is loaded before reading env vars.
    """
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    vision_model: str = field(default_factory=lambda: os.getenv("MULTIMODAL_MODEL", "google/gemini-2.5-flash-lite-preview-09-2025"))
    vision_api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY"))
    storage_dir: str = field(default_factory=lambda: os.getenv("POSTER_STORAGE_DIR", "storage/posters"))
    similarity_threshold: float = field(default_factory=lambda: float(os.getenv("SSCD_THRESHOLD", "0.90")))
    batch_size: int = 40
    gcs_bucket: str = field(default_factory=lambda: os.getenv("GCS_BUCKET_NAME", "localpulse-posters"))

# Firebase Admin SDK - initialized lazily
_firebase_app = None

# Global database pool (initialized on startup)
_db_pool: Pool = None
_ingestion_pipeline: PosterIngestionPipeline = None
_combined_processor: 'CombinedProcessor' = None


async def init_app_state():
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    global _db_pool, _ingestion_pipeline, _combined_processor

    logger.info("Initializing application state...")

    # Initialize database pool
    _db_pool = await get_database_pool()
    logger.info("✅ Database pool initialized")

    # Initialize ingestion pipeline (legacy /ingest endpoint)
    # Make this optional - only initialize if MoondreamPosterDetector is available
    try:
        _ingestion_pipeline = PosterIngestionPipeline(
            db_pool=_db_pool,
            storage_dir=os.getenv("POSTER_STORAGE_DIR", "storage/posters"),
            similarity_threshold=float(os.getenv("SSCD_THRESHOLD", "0.90"))
        )
        logger.info("✅ Ingestion pipeline initialized (legacy)")
    except ImportError as e:
        logger.warning(f"⚠️  Legacy ingestion pipeline not available: {e}")
        logger.warning("   Legacy /ingest endpoint will not work. Use /upload endpoint instead.")
        _ingestion_pipeline = None
    
    # Initialize combined processor (/upload endpoint with detection+vision)
    config = CombinedConfig()
    _combined_processor = CombinedProcessor(db_pool=_db_pool, config=config)
    logger.info("✅ Stage 1 processor initialized (SSCD dedupe + QR decode)")


async def shutdown_app_state():
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    global _db_pool

    if _db_pool:
        await _db_pool.close()
        logger.info("✅ Database pool closed")


async def get_ingestion_pipeline() -> PosterIngestionPipeline:
    """
    Dependency injection for ingestion pipeline.

    Usage in routes:
        async def endpoint(pipeline = Depends(get_ingestion_pipeline)):
            result = await pipeline.ingest(...)
    """
    if _ingestion_pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Legacy ingestion pipeline not available. Use /upload endpoint instead."
        )
    return _ingestion_pipeline


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    if _db_pool is None:
        raise HTTPException(
            status_code=503,
            detail="Database not connected"
        )
    return _db_pool


async def get_combined_processor() -> CombinedProcessor:
    """Dependency injection for combined processor."""
    if _combined_processor is None:
        raise HTTPException(
            status_code=503,
            detail="Combined processor not initialized"
        )
    return _combined_processor


# ============================================================================
# Firebase Authentication
# ============================================================================

def _get_firebase_app():
    """
    Lazily initialize Firebase Admin SDK.
    
    Uses default credentials from GOOGLE_APPLICATION_CREDENTIALS 
    or GCP metadata service when running on Cloud Run.
    
    @rtype: firebase_admin.App
    @return: Initialized Firebase app
    """
    global _firebase_app
    
    if _firebase_app is not None:
        return _firebase_app
    
    try:
        import firebase_admin
        from firebase_admin import credentials
        
        # Initialize with default credentials (uses ADC or metadata service)
        # Project ID is inferred from GCP_PROJECT or GCLOUD_PROJECT env vars
        project_id = os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
        
        _firebase_app = firebase_admin.initialize_app(
            options={"projectId": project_id}
        )
        logger.info(f"✅ Firebase Admin SDK initialized for project: {project_id}")
        return _firebase_app
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize Firebase Admin SDK: {e}")
        raise HTTPException(
            status_code=503,
            detail="Authentication service unavailable"
        )


def _get_allowed_emails() -> List[str]:
    """
    Get list of allowed email addresses for upload access.
    
    Reads from UPLOAD_ALLOWED_EMAILS environment variable (JSON array)
    or from Secret Manager.
    
    SECURITY: This function implements fail-secure behavior. If the whitelist
    cannot be loaded for any reason (Secret Manager unavailable, parse error,
    misconfiguration), it returns an empty list. The caller (verify_firebase_token)
    then denies ALL uploads when the whitelist is empty. This ensures we fail
    closed rather than accidentally allowing unauthorized access.
    
    @rtype: List[str]
    @return: List of allowed email addresses (lowercase), empty list on any error
    """
    emails_json = os.getenv("UPLOAD_ALLOWED_EMAILS")
    
    if not emails_json:
        # Try Secret Manager
        try:
            from google.cloud import secretmanager
            client = secretmanager.SecretManagerServiceClient()
            project_id = os.getenv("GCP_PROJECT") or os.getenv("GCLOUD_PROJECT") or "localpulse-469114"
            secret_name = f"projects/{project_id}/secrets/UPLOAD_ALLOWED_EMAILS/versions/latest"
            response = client.access_secret_version(request={"name": secret_name})
            emails_json = response.payload.data.decode("UTF-8")
            logger.info("✅ Loaded allowed emails from Secret Manager")
        except Exception as e:
            # SAFE TO CONTINUE: Fail-secure - returning empty list causes verify_firebase_token
            # to deny all uploads. We log the error for debugging but don't crash the service.
            # This handles: Secret Manager unavailable, secret doesn't exist, permission denied.
            logger.warning(f"⚠️  Could not load UPLOAD_ALLOWED_EMAILS from Secret Manager: {e}")
            return []
    
    if not emails_json:
        logger.warning("⚠️  UPLOAD_ALLOWED_EMAILS not configured - uploads disabled")
        return []
    
    try:
        emails = json.loads(emails_json)
        if isinstance(emails, list):
            normalized = [email.lower().strip() for email in emails if email]
            logger.info(f"✅ Loaded {len(normalized)} allowed email(s)")
            return normalized
        else:
            # SAFE TO CONTINUE: Fail-secure - invalid format means deny all uploads
            logger.error(f"❌ UPLOAD_ALLOWED_EMAILS must be a JSON array")
            return []
    except json.JSONDecodeError as e:
        # SAFE TO CONTINUE: Fail-secure - malformed JSON means deny all uploads
        logger.error(f"❌ Failed to parse UPLOAD_ALLOWED_EMAILS: {e}")
        return []


async def verify_firebase_token(
    authorization: Optional[str] = Header(None, alias="Authorization")
) -> str:
    """
    Verify Firebase ID token from Authorization header.
    
    Expected format: "Bearer <id_token>"
    
    In LOCAL_MODE, skips Firebase authentication and returns a mock email.
    
    @param authorization: Authorization header value
    @rtype: str
    @return: Verified user email address (or mock email in LOCAL_MODE)
    @raises HTTPException: If token is missing, invalid, or user not authorized (only in production)
    """
    # Check LOCAL_MODE (case-insensitive, accepts "true", "1", "yes")
    local_mode_env = os.getenv("LOCAL_MODE", "").lower()
    is_local_mode = local_mode_env in ("true", "1", "yes")
    
    logger.info(f"🔍 Auth check: LOCAL_MODE={os.getenv('LOCAL_MODE')}, is_local_mode={is_local_mode}, has_auth_header={bool(authorization)}")
    
    if is_local_mode:
        mock_email = "local-dev@localpulse.nl"
        logger.info(f"🏠 LOCAL_MODE detected (env={os.getenv('LOCAL_MODE')}): Skipping Firebase auth, using mock email: {mock_email}")
        return mock_email
    
    if not authorization:
        logger.warning("❌ Missing Authorization header")
        raise HTTPException(
            status_code=401,
            detail="Missing Authorization header"
        )
    
    # Extract token from "Bearer <token>"
    parts = authorization.split(" ")
    if len(parts) != 2 or parts[0].lower() != "bearer":
        logger.warning("❌ Invalid Authorization header format")
        raise HTTPException(
            status_code=401,
            detail="Invalid Authorization header format. Expected: Bearer <token>"
        )
    
    id_token = parts[1]
    
    try:
        # Initialize Firebase if needed
        _get_firebase_app()
        
        from firebase_admin import auth
        
        # Verify the ID token
        decoded_token = auth.verify_id_token(id_token)
        
        email = decoded_token.get("email")
        if not email:
            logger.warning("❌ Token missing email claim")
            raise HTTPException(
                status_code=401,
                detail="Token missing email claim"
            )
        
        email = email.lower().strip()
        logger.info(f"✅ Verified Firebase token for: {email}")
        
        # Check email whitelist
        allowed_emails = _get_allowed_emails()
        
        if not allowed_emails:
            logger.error("❌ No allowed emails configured - denying all uploads")
            raise HTTPException(
                status_code=403,
                detail="Upload feature is not configured. Contact administrator."
            )
        
        if email not in allowed_emails:
            logger.warning(f"❌ Email not in whitelist: {email}")
            raise HTTPException(
                status_code=403,
                detail="Your email is not authorized to upload posters."
            )
        
        logger.info(f"✅ User authorized: {email}")
        return email
        
    except HTTPException:
        # Re-raise HTTP exceptions as-is
        raise
    except Exception as e:
        logger.error(f"❌ Token verification failed: {e}")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token. Please sign in again."
        )


