"""
Sentry Configuration Module

Centralized Sentry initialization for all FastAPI services.
Provides consistent error tracking and performance monitoring.
"""

import logging

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from apps.shared.environment import get_environment
from apps.shared.gcp_secrets import get_secret
from apps.shared.settings import settings

logger = logging.getLogger(__name__)
PRODUCTION_ENVIRONMENT = "production"


def _get_sentry_dsn() -> str | None:
    """Get Sentry DSN with automatic environment detection."""
    return get_secret("SENTRY_DSN")


def init_sentry(service_name: str, dsn: str | None = None) -> None:
    """
    Initialize Sentry SDK for error tracking and performance monitoring.

    @param service_name: Name of the service (e.g., "ingestion-api", "frontend")
    @param dsn: Sentry DSN. If None, automatically fetches from env/Secret Manager.
    """
    environment = get_environment()
    normalized_environment = environment.strip().lower()
    sentry_enabled = normalized_environment == PRODUCTION_ENVIRONMENT

    logger.info(
        "Sentry startup config: service=%s environment=%s sentry_enabled=%s",
        service_name,
        environment,
        sentry_enabled,
    )
    if not sentry_enabled:
        logger.info(
            "Sentry disabled for %s: ENVIRONMENT=%s (only %s enables Sentry)",
            service_name,
            environment,
            PRODUCTION_ENVIRONMENT,
        )
        return

    dsn = dsn or _get_sentry_dsn()

    if not dsn:
        logger.warning("SENTRY_DSN not found in production - Sentry monitoring disabled")
        return

    logging_integration = LoggingIntegration(
        level=logging.INFO,
        event_level=logging.ERROR,
    )

    def _filter_spotify_404_errors(event: dict, _hint: dict) -> dict | None:
        """Filter out expected Spotify 404 errors from Sentry."""
        logger_name = event.get("logger")
        message = event.get("message", "")
        tags = event.get("tags", {})

        if (
            logger_name == "spotipy.client"
            and ("404" in message or "returned 404" in message)
            and ("/v1/recommendations" in message or "recommendations" in message.lower())
        ):
            return None

        if tags.get("spotify_404_expected") == "true":
            return None

        return event

    sentry_sdk.init(
        dsn=dsn,
        environment=normalized_environment,
        integrations=[
            FastApiIntegration(transaction_style="endpoint"),
            StarletteIntegration(transaction_style="endpoint"),
            logging_integration,
        ],
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        send_default_pii=False,
        server_name=service_name,
        release=settings.sentry_release,
        before_send_transaction=lambda event, _hint: None
        if event.get("transaction") == "/health"
        else event,
        before_send=_filter_spotify_404_errors,
    )

    logger.info("Sentry initialized for %s (environment: %s)", service_name, normalized_environment)
