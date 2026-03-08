"""
Sentry Configuration Module

Centralized Sentry initialization for all FastAPI services.
Provides consistent error tracking and performance monitoring.
"""

import logging
from collections.abc import Callable
from typing import Any

import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.logging import LoggingIntegration
from sentry_sdk.integrations.starlette import StarletteIntegration

from local_pulse.shared.environment import get_environment
from local_pulse.shared.secrets import get_secret
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)
PRODUCTION_ENVIRONMENT = "production"
HEALTH_TRANSACTION_PATH = "/health"
EXPECTED_SPOTIFY_TAG = "spotify_404_expected"
EXPECTED_SPOTIFY_TAG_VALUE = "true"
SPOTIFY_CLIENT_LOGGER = "spotipy.client"
SPOTIFY_RECOMMENDATIONS_PATH = "/v1/recommendations"
QUOTED_DSN_MIN_LENGTH = 2

SentryEvent = dict[str, Any]
SentryHint = dict[str, Any]
SentryFilter = Callable[[SentryEvent], bool]


def _get_sentry_dsn() -> str | None:
    """Get Sentry DSN with automatic environment detection."""
    return get_secret("SENTRY_DSN")


def _normalize_environment(environment: str) -> str:
    return environment.strip().lower()


def _normalize_dsn(dsn: str | None) -> str | None:
    if dsn is None:
        return None

    normalized = dsn.strip()
    if (
        len(normalized) >= QUOTED_DSN_MIN_LENGTH
        and normalized[0] == normalized[-1]
        and normalized[0] in {'"', "'"}
    ):
        normalized = normalized[1:-1].strip()

    return normalized or None


def _is_sentry_enabled(environment: str) -> bool:
    return environment == PRODUCTION_ENVIRONMENT


def _build_logging_integration() -> LoggingIntegration:
    return LoggingIntegration(
        level=logging.INFO,
        event_level=logging.ERROR,
    )


def _build_integrations(logging_integration: LoggingIntegration) -> list[object]:
    return [
        FastApiIntegration(transaction_style="endpoint"),
        StarletteIntegration(transaction_style="endpoint"),
        logging_integration,
    ]


def _is_spotify_recommendations_404(event: SentryEvent) -> bool:
    logger_name = event.get("logger")
    message = str(event.get("message", ""))
    if logger_name != SPOTIFY_CLIENT_LOGGER:
        return False
    if "404" not in message and "returned 404" not in message:
        return False
    return SPOTIFY_RECOMMENDATIONS_PATH in message or "recommendations" in message.lower()


def _is_expected_spotify_404(event: SentryEvent) -> bool:
    tags = event.get("tags", {})
    if not isinstance(tags, dict):
        return False
    return tags.get(EXPECTED_SPOTIFY_TAG) == EXPECTED_SPOTIFY_TAG_VALUE


EVENT_FILTER_REGISTRY: tuple[SentryFilter, ...] = (
    _is_spotify_recommendations_404,
    _is_expected_spotify_404,
)


def _before_send(event: SentryEvent, _hint: SentryHint) -> SentryEvent | None:
    for event_filter in EVENT_FILTER_REGISTRY:
        if event_filter(event):
            return None
    return event


def _should_drop_transaction(event: SentryEvent) -> bool:
    return event.get("transaction") == HEALTH_TRANSACTION_PATH


TRANSACTION_FILTER_REGISTRY: tuple[SentryFilter, ...] = (_should_drop_transaction,)


def _before_send_transaction(event: SentryEvent, _hint: SentryHint) -> SentryEvent | None:
    for event_filter in TRANSACTION_FILTER_REGISTRY:
        if event_filter(event):
            return None
    return event


def init_sentry(service_name: str, dsn: str | None = None) -> None:
    """
    Initialize Sentry SDK for error tracking and performance monitoring.

    @param service_name: Name of the service (e.g., "ingestion-api", "frontend")
    @param dsn: Sentry DSN. If None, automatically fetches from environment.
    """
    environment = get_environment()
    normalized_environment = _normalize_environment(environment)
    sentry_enabled = _is_sentry_enabled(normalized_environment)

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

    dsn = _normalize_dsn(dsn or _get_sentry_dsn())

    if not dsn:
        logger.warning("SENTRY_DSN not found in production - Sentry monitoring disabled")
        return

    logging_integration = _build_logging_integration()

    sentry_sdk.init(
        dsn=dsn,
        environment=normalized_environment,
        integrations=_build_integrations(logging_integration),
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        send_default_pii=False,
        server_name=service_name,
        release=settings.sentry_release,
        before_send_transaction=_before_send_transaction,
        before_send=_before_send,
    )

    logger.info("Sentry initialized for %s (environment: %s)", service_name, normalized_environment)
