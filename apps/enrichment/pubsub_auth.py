"""Pub/Sub authentication helpers for the enrichment API."""

import logging
import secrets

import google.auth.transport.requests
from fastapi import Header, HTTPException
from google.oauth2 import id_token

from apps.shared.settings import settings

logger = logging.getLogger(__name__)


def _is_local_development_mode() -> bool:
    """
    Check if we're running in local development mode with Pub/Sub emulator.

    Local development mode requires BOTH:
    1. SKIP_PUBSUB_AUTH=true (explicit opt-in)
    2. PUBSUB_EMULATOR_HOST is set (proves we're using the emulator)
    """
    skip_auth = settings.skip_pubsub_auth
    emulator_host = settings.pubsub_emulator_host
    return skip_auth and emulator_host is not None


def _validate_auth_bypass_safety() -> None:
    """
    Validate that auth bypass is only enabled in safe local environments.

    Called at startup to fail fast if misconfigured.
    """
    skip_auth = settings.skip_pubsub_auth
    emulator_host = settings.pubsub_emulator_host

    if skip_auth and not emulator_host:
        raise RuntimeError(
            "SECURITY ERROR: SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not. "
            "This configuration is not allowed. The auth bypass is only permitted when "
            "using the Pub/Sub emulator in local development. Either:\n"
            "  1. Remove SKIP_PUBSUB_AUTH (recommended for production)\n"
            "  2. Set PUBSUB_EMULATOR_HOST to use the Pub/Sub emulator (local dev only)"
        )

    if skip_auth and emulator_host:
        logger.warning(
            "SECURITY WARNING: Pub/Sub authentication bypass is ACTIVE. "
            "This is only safe in local development with the Pub/Sub emulator. "
            "Emulator host: %s",
            emulator_host,
        )


def _get_pubsub_service_account() -> str:
    """
    Get the expected Pub/Sub service account email for OIDC verification.

    @raises HTTPException: 503 if service account is not configured
    """
    service_account = settings.pubsub_service_account_email
    if not service_account:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_SERVICE_ACCOUNT_EMAIL environment variable not configured. "
            "Set it to the Pub/Sub push subscription service account email for secure OIDC verification.",
        )
    return service_account


def _get_pubsub_audience() -> str:
    """
    Get the expected audience for Pub/Sub OIDC token verification.

    @raises HTTPException: 503 if audience is not configured
    """
    audience = settings.pubsub_audience
    if not audience:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_AUDIENCE environment variable not configured. "
            "Set it to the Cloud Run service URL for secure OIDC verification.",
        )
    return audience


async def verify_pubsub_token(
    authorization: str | None = Header(None, alias="Authorization"),
) -> bool:
    """
    Verify Pub/Sub push subscription OIDC JWT token.

    @raises HTTPException: 401 if invalid or missing, 403 if unauthorized, 503 if misconfigured
    """
    if _is_local_development_mode():
        logger.debug(
            "Skipping Pub/Sub auth (local development mode with emulator at %s)",
            settings.pubsub_emulator_host,
        )
        return True

    if not authorization:
        logger.warning("Missing Pub/Sub Authorization header")
        raise HTTPException(status_code=401, detail="Missing Authorization header")

    if not authorization.startswith("Bearer "):
        logger.warning("Invalid Pub/Sub authorization format")
        raise HTTPException(status_code=401, detail="Invalid authorization format")

    token = authorization[7:]  # Remove "Bearer " prefix

    try:
        expected_audience = _get_pubsub_audience()

        request = google.auth.transport.requests.Request()
        claims = id_token.verify_oauth2_token(token, request, audience=expected_audience)

        issuer = claims.get("iss", "")
        if issuer not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning("Invalid Pub/Sub token issuer: %s", issuer)
            raise HTTPException(status_code=403, detail="Invalid token issuer")

        email = claims.get("email", "")
        expected_email = _get_pubsub_service_account()
        if not secrets.compare_digest(email, expected_email):
            logger.warning(
                "Unexpected Pub/Sub service account: %s (expected %s)",
                email,
                expected_email,
            )
            raise HTTPException(status_code=403, detail="Unauthorized service account")

        if not claims.get("email_verified", False):
            logger.warning("Pub/Sub token email not verified: %s", email)
            raise HTTPException(status_code=403, detail="Email not verified")

        logger.debug("Pub/Sub token verified for: %s", email)
        return True

    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Pub/Sub token verification failed: %s", exc)
        raise HTTPException(status_code=401, detail="Invalid Pub/Sub token") from exc
