"""Consent preference routes for the frontend API."""

from __future__ import annotations

import hashlib
import logging
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.api.event_routes import extract_ip_region
from local_pulse.public_runtime.api.route_constants import CONSENT_VERSION
from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer
from local_pulse.shared.auth import get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter()
settings = get_settings()

CONSENT_TOKEN_BYTES = 32
OptionalUser = Annotated[dict[str, Any] | None, Depends(get_optional_user)]


class ConsentUpdateRequest(BaseModel):
    """Payload to store consent preferences."""

    model_config = ConfigDict(str_strip_whitespace=True)

    analytics: Literal["minimal", "full", "none"] = Field(
        ..., description="Analytics consent level"
    )


class ConsentPreferencesResponse(BaseModel):
    """Consent preferences returned to the client."""

    version: int
    timestamp: str
    essential: Literal[True]
    analytics: Literal["minimal", "full", "none"]


class ConsentStatusResponse(BaseModel):
    """Consent status payload."""

    preferences: ConsentPreferencesResponse | None


def _hash_consent_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _build_cookie_response(
    *,
    token: str,
    preferences: ConsentPreferencesResponse,
) -> JSONResponse:
    response = JSONResponse(content={"preferences": preferences.model_dump()})
    response.set_cookie(
        key=settings.consent_cookie_name,
        value=token,
        max_age=settings.consent_cookie_max_age_seconds,
        secure=settings.consent_cookie_secure,
        httponly=True,
        samesite=settings.consent_cookie_samesite,
        domain=settings.consent_cookie_domain,
        path=settings.consent_cookie_path,
    )
    return response


@contextmanager
def _consent_route_timing(label: str):
    total_start = start_timer()
    try:
        yield
    finally:
        log_timing_always(logger=logger, label=label, start=total_start)


@router.get("/api/consent", response_model=ConsentStatusResponse)
async def get_consent_status(request: Request) -> JSONResponse:
    """Return stored consent preferences if a valid consent cookie exists."""
    with _consent_route_timing("api.consent.get.total"):
        token = request.cookies.get(settings.consent_cookie_name)
        if not token:
            return JSONResponse(content={"preferences": None})

        token_hash = _hash_consent_token(token)

        try:
            db_start = start_timer()
            record = await db.fetch_consent_by_token_hash(token_hash)
            log_timing(logger=logger, label="api.consent.get.db", start=db_start)
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to fetch consent record",
                detail="Failed to fetch consent preferences",
            )

        if not record:
            response = JSONResponse(content={"preferences": None})
            response.delete_cookie(
                key=settings.consent_cookie_name,
                domain=settings.consent_cookie_domain,
                path=settings.consent_cookie_path,
            )
            return response

        preferences = ConsentPreferencesResponse(
            version=record["consent_version"],
            timestamp=record["created_at"].astimezone(timezone.utc).isoformat(),
            essential=True,
            analytics=record["analytics_level"],
        )

        return JSONResponse(content={"preferences": preferences.model_dump()})


@router.post("/api/consent", response_model=ConsentStatusResponse)
async def set_consent_status(
    request: Request,
    payload: ConsentUpdateRequest,
    user: OptionalUser,
) -> JSONResponse:
    """Persist consent preferences and set the consent cookie."""
    with _consent_route_timing("api.consent.set.total"):
        token = secrets.token_urlsafe(CONSENT_TOKEN_BYTES)
        token_hash = _hash_consent_token(token)
        created_at = datetime.now(timezone.utc)

        record_payload = {
            "token_hash": token_hash,
            "consent_version": CONSENT_VERSION,
            "essential": True,
            "analytics_level": payload.analytics,
            "user_id": user.get("id") if user else None,
            "ip_region": extract_ip_region(dict(request.headers)),
            "user_agent": request.headers.get("user-agent"),
        }

        try:
            db_start = start_timer()
            record = await db.record_consent(record_payload)
            log_timing(logger=logger, label="api.consent.set.db", start=db_start)
        except Exception as exc:
            raise_internal_error(
                logger=logger,
                exc=exc,
                log_message="Failed to record consent",
                detail="Failed to store consent preferences",
            )

        timestamp = record.get("created_at", created_at)
        preferences = ConsentPreferencesResponse(
            version=record.get("consent_version", CONSENT_VERSION),
            timestamp=timestamp.astimezone(timezone.utc).isoformat(),
            essential=True,
            analytics=record.get("analytics_level", payload.analytics),
        )

        return _build_cookie_response(token=token, preferences=preferences)
