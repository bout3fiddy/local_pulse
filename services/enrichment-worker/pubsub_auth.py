"""Pub/Sub auth primitives for enrichment API routes."""

from __future__ import annotations

import logging
import secrets
from collections.abc import Callable

import google.auth.transport.requests
from fastapi import HTTPException
from google.auth import exceptions as google_auth_exceptions
from google.oauth2 import id_token


def is_local_development_mode(
    *,
    skip_pubsub_auth: bool,
    pubsub_emulator_host: str | None,
) -> bool:
    """Return true only for explicit local Pub/Sub emulator mode."""

    return skip_pubsub_auth and pubsub_emulator_host is not None


def validate_auth_bypass_safety(
    *,
    skip_pubsub_auth: bool,
    pubsub_emulator_host: str | None,
    logger: logging.Logger,
) -> None:
    """Fail fast when auth bypass is enabled without Pub/Sub emulator."""

    if skip_pubsub_auth and not pubsub_emulator_host:
        raise RuntimeError(
            "SECURITY ERROR: SKIP_PUBSUB_AUTH=true is set but PUBSUB_EMULATOR_HOST is not. "
            "This configuration is not allowed. The auth bypass is only permitted when "
            "using the Pub/Sub emulator in local development. Either:\n"
            "  1. Remove SKIP_PUBSUB_AUTH (recommended for production)\n"
            "  2. Set PUBSUB_EMULATOR_HOST to use the Pub/Sub emulator (local dev only)"
        )

    if skip_pubsub_auth and pubsub_emulator_host:
        logger.warning(
            "SECURITY WARNING: Pub/Sub authentication bypass is ACTIVE. "
            "This is only safe in local development with the Pub/Sub emulator. "
            "Emulator host: %s",
            pubsub_emulator_host,
        )


def require_pubsub_service_account(service_account: str | None) -> str:
    """Return expected service account email or raise when missing."""

    if not service_account:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_SERVICE_ACCOUNT_EMAIL environment variable not configured. "
            "Set it to the Pub/Sub push subscription service account email for secure OIDC verification.",
        )
    return service_account


def require_pubsub_audience(audience: str | None) -> str:
    """Return expected audience or raise when missing."""

    if not audience:
        raise HTTPException(
            status_code=503,
            detail="PUBSUB_AUDIENCE environment variable not configured. "
            "Set it to the Cloud Run service URL for secure OIDC verification.",
        )
    return audience


def verify_pubsub_oidc_token(
    *,
    token: str,
    expected_audience: str,
    logger: logging.Logger,
    expected_service_account: str | None = None,
    resolve_service_account: Callable[[], str] | None = None,
) -> None:
    """Verify Google-issued Pub/Sub OIDC token and service account claims."""

    try:
        request = google.auth.transport.requests.Request()
        claims = id_token.verify_oauth2_token(token, request, audience=expected_audience)

        issuer = claims.get("iss", "")
        if issuer not in ("accounts.google.com", "https://accounts.google.com"):
            logger.warning("Invalid Pub/Sub token issuer: %s", issuer)
            raise HTTPException(status_code=403, detail="Invalid token issuer")

        resolved_service_account = expected_service_account
        if resolved_service_account is None:
            if resolve_service_account is None:
                raise HTTPException(status_code=503, detail="Unauthorized service account")
            resolved_service_account = resolve_service_account()

        email = claims.get("email", "")
        if not secrets.compare_digest(email, resolved_service_account):
            logger.warning(
                "Unexpected Pub/Sub service account: %s (expected %s)",
                email,
                resolved_service_account,
            )
            raise HTTPException(status_code=403, detail="Unauthorized service account")

        if not claims.get("email_verified", False):
            logger.warning("Pub/Sub token email not verified: %s", email)
            raise HTTPException(status_code=403, detail="Email not verified")

        logger.debug("Pub/Sub token verified for: %s", email)
    except HTTPException:
        raise
    except ValueError as exc:
        logger.warning("Invalid Pub/Sub token: %s", exc)
        raise HTTPException(status_code=401, detail="Invalid Pub/Sub token") from exc
    except google_auth_exceptions.TransportError as exc:
        logger.error("Pub/Sub token verifier transport failure: %s", exc)
        raise HTTPException(status_code=503, detail="Pub/Sub token verifier unavailable") from exc
    except Exception as exc:
        logger.error("Pub/Sub token verification dependency failure: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="Pub/Sub token verification dependency failure",
        ) from exc
