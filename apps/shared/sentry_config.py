"""
Sentry Configuration Module

Purpose:
    Centralized Sentry initialization for all FastAPI services.
    Provides consistent error tracking and performance monitoring.

Usage:
    Import and call init_sentry() at the start of each FastAPI app.
    Automatically fetches SENTRY_DSN from environment variable or Google Secret Manager.
"""

import logging
import os
from typing import Optional

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

logger = logging.getLogger(__name__)


def _is_cloud_run() -> bool:
    """
    Detect if running in Google Cloud Run.

    @rtype: bool
    @return: True if running in Cloud Run, False otherwise
    """
    return os.getenv("K_SERVICE") is not None


def _get_secret_from_gcp(secret_name: str, project_id: str = "localpulse-469114") -> Optional[str]:
    """
    Fetch secret from Google Cloud Secret Manager.

    @type secret_name: str
    @param secret_name: Name of the secret in Secret Manager

    @type project_id: str
    @param project_id: GCP project ID

    @rtype: Optional[str]
    @return: Secret value or None if not found
    """
    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"

        response = client.access_secret_version(request={"name": name})
        secret_value = response.payload.data.decode("UTF-8")

        logger.debug(f"✅ Loaded secret '{secret_name}' from Secret Manager")
        return secret_value

    except Exception as e:
        logger.debug(f"Secret '{secret_name}' not in Secret Manager: {e}")
        return None


def _get_sentry_dsn() -> Optional[str]:
    """
    Get Sentry DSN with automatic environment detection.

    Priority:
    1. Environment variable SENTRY_DSN (if already set)
    2. Google Secret Manager (if running in Cloud Run)
    3. .env file (if running locally)

    @rtype: Optional[str]
    @return: Sentry DSN or None if not found
    """
    # Check if already set in environment
    dsn = os.getenv("SENTRY_DSN")
    if dsn:
        return dsn

    # Detect environment and fetch accordingly
    if _is_cloud_run():
        logger.debug("🔐 Fetching SENTRY_DSN from Google Secret Manager")
        return _get_secret_from_gcp("SENTRY_DSN")
    else:
        # Running locally - load from .env
        try:
            from dotenv import load_dotenv

            load_dotenv()
            return os.getenv("SENTRY_DSN")
        except ImportError:
            logger.debug("python-dotenv not installed, skipping .env file")
            return None
        except Exception as e:
            logger.debug(f"Failed to load .env file: {e}")
            return None


def init_sentry(service_name: str, dsn: Optional[str] = None) -> None:
    """
    Initialize Sentry SDK for error tracking and performance monitoring.

    Automatically fetches SENTRY_DSN from environment variable or Google Secret Manager.
    If DSN is not found, Sentry monitoring is disabled (logs warning only).

    @type service_name: str
    @param service_name: Name of the service (e.g., "ingestion-api", "frontend", "enrichment-worker")

    @type dsn: Optional[str]
    @param dsn: Sentry DSN. If None, automatically fetches from env/Secret Manager.

    @rtype: None
    @return: None
    """
    dsn = dsn or _get_sentry_dsn()

    if not dsn:
        logger.warning("⚠️  SENTRY_DSN not found - Sentry monitoring disabled")
        return

    environment = os.getenv("ENVIRONMENT", "development")

    # Configure logging integration to capture errors
    logging_integration = LoggingIntegration(
        level=logging.INFO,  # Capture info and above
        event_level=logging.ERROR,  # Send errors as events
    )

    def _filter_spotify_404_errors(event: dict, hint: dict) -> Optional[dict]:  # noqa: ARG001
        """
        Filter out expected Spotify 404 errors from Sentry.

        Only suppresses 404 errors from the recommendations API endpoint when we're
        trying to get related artists after already finding artists. This is expected
        when artists don't have sufficient data for recommendations.

        Other Spotify API 404 errors (search, artist details, etc.) are still reported.

        @type event: dict
        @param event: Sentry event dictionary
        @type hint: dict
        @param hint: Event hint dictionary
        @rtype: Optional[dict]
        @return: Event dict if should be sent, None if should be filtered out
        """
        # Check if this is a Spotify API 404 error
        logger_name = event.get("logger")
        message = event.get("message", "")
        tags = event.get("tags", {})

        # Only filter spotipy.client logger errors that are 404s AND from recommendations endpoint
        if (
            logger_name == "spotipy.client"
            and ("404" in message or "returned 404" in message)
            and ("/v1/recommendations" in message or "recommendations" in message.lower())
        ):
            # This is an expected 404 from recommendations API - suppress from Sentry
            # This endpoint is called AFTER we've already found artists, so 404s are expected
            return None
        # Other 404s (search, artist details, etc.) are still reported

        # Check tags for expected Spotify 404s (backup method)
        if tags.get("spotify_404_expected") == "true":
            return None

        return event

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            StarletteIntegration(transaction_style="endpoint"),
            logging_integration,
        ],
        # Performance monitoring
        traces_sample_rate=0.1,  # 10% of transactions
        profiles_sample_rate=0.1,  # 10% for profiling (if enabled)
        # Privacy: don't send user data
        send_default_pii=False,
        # Service identification
        server_name=service_name,
        # Release tracking (optional - set via env var)
        release=os.getenv("SENTRY_RELEASE"),
        # Filter out health checks from performance monitoring
        before_send_transaction=lambda event, _hint: None
        if event.get("transaction") == "/health"
        else event,
        # Filter out expected Spotify 404 errors
        before_send=_filter_spotify_404_errors,
    )

    logger.info(f"✅ Sentry initialized for {service_name} (environment: {environment})")
