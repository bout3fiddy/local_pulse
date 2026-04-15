"""User profile routes for the frontend API."""

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator

from local_pulse.public_runtime.api._route_helpers import (
    get_current_runtime_user as get_current_user,
)
from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.api.route_constants import (
    AVATAR_FILE_EXTENSION,
    AVATAR_PATH_MAX_LENGTH,
    ONBOARDING_CITIES_MAX,
)
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.services.avatar_service import process_avatar_upload
from local_pulse.public_runtime.services.like_service import LikeService, get_like_service
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer
from local_pulse.shared.entity_limits import (
    DISPLAY_NAME_MAX_LENGTH,
    DISPLAY_NAME_MIN_LENGTH,
    MAX_CITY_NAME_LENGTH,
    MIN_CITY_NAME_LENGTH,
)
from local_pulse.shared.object_storage_client import get_object_storage_client
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import AVATAR_SIGNED_URL_TTL_SECONDS

logger = logging.getLogger(__name__)
router = APIRouter()
_storage = get_object_storage_client()


class UpdateProfileRequest(BaseModel):
    """Request body for updating user profile and onboarding metadata."""

    model_config = ConfigDict(str_strip_whitespace=True)

    display_name: str | None = Field(
        None,
        min_length=DISPLAY_NAME_MIN_LENGTH,
        max_length=DISPLAY_NAME_MAX_LENGTH,
        description="User display name",
    )
    cities: list[str] | None = Field(
        None,
        max_length=ONBOARDING_CITIES_MAX,
        description="Preferred cities",
    )
    avatar_path: str | None = Field(
        None,
        max_length=AVATAR_PATH_MAX_LENGTH,
        description="Storage path for uploaded avatar",
    )
    onboarding_prompted_at: datetime | None = Field(
        None,
        description="Timestamp when onboarding modal was first shown",
    )

    @field_validator("cities")
    @classmethod
    def validate_cities(cls, cities: list[str] | None) -> list[str] | None:
        if cities is None:
            return None
        if not cities:
            raise ValueError("At least one city is required")
        if len(cities) > ONBOARDING_CITIES_MAX:
            raise ValueError(f"Max {ONBOARDING_CITIES_MAX} cities allowed")

        normalized: list[str] = []
        seen: set[str] = set()
        for city in cities:
            trimmed = city.strip()
            if not trimmed:
                raise ValueError("City cannot be empty")
            if len(trimmed) < MIN_CITY_NAME_LENGTH:
                raise ValueError(f"City name must be at least {MIN_CITY_NAME_LENGTH} characters")
            if len(trimmed) > MAX_CITY_NAME_LENGTH:
                raise ValueError(f"City name must be at most {MAX_CITY_NAME_LENGTH} characters")
            key = trimmed.casefold()
            if key in seen:
                continue
            seen.add(key)
            normalized.append(trimmed)
        return normalized

    @field_validator("onboarding_prompted_at")
    @classmethod
    def validate_onboarding_prompted_at(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("onboarding_prompted_at must include timezone info")
        return value


def validate_avatar_path_ownership(avatar_path: str | None, user_id: str) -> str | None:
    """
    Validate that the avatar_path belongs to the authenticated user.

    Security: Prevents IDOR attacks where a user could set avatar_path to another
    user's avatar key and obtain signed URLs to unauthorized objects.
    """
    if avatar_path is None:
        return None

    # Avatar paths must follow the format: {avatar_storage_prefix}/{user_id}/{filename}
    expected_prefix = f"{settings.avatar_storage_prefix}/{user_id}/"

    if not avatar_path.startswith(expected_prefix):
        raise HTTPException(
            status_code=403,
            detail="Avatar path does not belong to the authenticated user",
        )

    return avatar_path


class UploadAvatarResponse(BaseModel):
    avatar_path: str
    avatar_url: str


def _resolve_avatar_update(request: UpdateProfileRequest, user_id: str) -> tuple[str | None, bool]:
    # Check if avatar_path was explicitly provided in the request
    # This distinguishes between "not provided" (keep existing) vs "explicitly null" (clear avatar)
    avatar_explicitly_provided = "avatar_path" in request.model_fields_set
    validated_avatar_path = validate_avatar_path_ownership(request.avatar_path, user_id)
    clear_avatar = avatar_explicitly_provided and validated_avatar_path is None
    return validated_avatar_path, clear_avatar


def _extract_cities(profile: dict[str, Any] | None) -> list[str]:
    """Extract cities list from profile dict, with a type guard for safety.

    asyncpg returns jsonb as a string by default (no codec registered),
    so we handle both parsed lists and JSON strings.
    """
    raw = (profile or {}).get("cities") or []
    parsed = parse_json_field(raw)
    return parsed if isinstance(parsed, list) else []


def _build_profile_response(
    profile: dict[str, Any] | None,
    avatar_url: str | None,
    cities: list[str],
) -> dict[str, Any]:
    profile_data = profile or {}
    return {
        "display_name": profile_data.get("display_name"),
        "avatar_url": avatar_url,
        "avatar_path": profile_data.get("avatar_url"),
        "cities": cities,
        "onboarding_prompted_at": profile_data.get("onboarding_prompted_at"),
    }


def _extract_avatar_path(profile: dict[str, Any] | None) -> str | None:
    if not profile:
        return None
    avatar_path = profile.get("avatar_url")
    return avatar_path if isinstance(avatar_path, str) else None


async def _sign_avatar_url(
    avatar_path: str | None,
    *,
    log_label: str | None = None,
    suppress_errors: bool = False,
) -> str | None:
    if not avatar_path:
        return None

    timer_start = start_timer() if log_label else None
    try:
        avatar_url = await _storage.create_signed_url(
            settings.avatar_bucket_name,
            avatar_path,
            AVATAR_SIGNED_URL_TTL_SECONDS,
        )
        if timer_start is not None and log_label:
            log_timing(logger=logger, label=log_label, start=timer_start)
        return avatar_url
    except Exception as exc:
        if suppress_errors:
            logger.error("Failed to create avatar signed URL: %s", exc, exc_info=True)
            return None
        raise


@router.get("/api/users/me")
async def get_current_user_profile(
    user: dict = Depends(get_current_user),  # noqa: B008
    like_service: LikeService = Depends(get_like_service),  # noqa: B008
) -> dict[str, Any]:
    """
    Get current user's profile.
    """
    total_start = start_timer()
    profile_start = start_timer()
    profile = await db.get_user_profile(user["id"])
    log_timing(logger=logger, label="api.users.me.profile", start=profile_start)

    likes_start = start_timer()
    likes = await like_service.get_user_likes(user["id"])
    log_timing(logger=logger, label="api.users.me.likes", start=likes_start)
    response_cities = _extract_cities(profile)

    avatar_path = _extract_avatar_path(profile)
    avatar_url = await _sign_avatar_url(
        avatar_path,
        log_label="api.users.me.avatar_signed_url",
        suppress_errors=True,
    )
    profile_payload = _build_profile_response(profile, avatar_url, response_cities)

    log_timing_always(logger=logger, label="api.users.me.total", start=total_start)
    return {
        "id": user["id"],
        "email": user["email"],
        **profile_payload,
        "likes_count": len(likes),
        "likes": likes,
    }


@router.put("/api/users/profile")
async def update_user_profile(
    request: UpdateProfileRequest,
    user: dict = Depends(get_current_user),  # noqa: B008
) -> dict[str, Any]:
    """Update the current user's profile and onboarding metadata."""
    try:
        validated_avatar_path, clear_avatar = _resolve_avatar_update(request, user["id"])

        profile = await db.create_or_update_profile(
            user_id=user["id"],
            email=user["email"],
            display_name=request.display_name,
            avatar_url=validated_avatar_path,
            onboarding_prompted_at=request.onboarding_prompted_at,
            clear_avatar=clear_avatar,
        )

        response_cities: list[str]
        if request.cities is not None:
            await db.update_user_cities(user["id"], request.cities)
            response_cities = request.cities
        else:
            response_cities = _extract_cities(profile)

        avatar_path = _extract_avatar_path(profile)
        avatar_url = await _sign_avatar_url(avatar_path)

        return _build_profile_response(profile, avatar_url, response_cities)

    except HTTPException:
        raise  # Re-raise HTTP exceptions (e.g., 403 from avatar validation)
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to update user profile",
            detail="Failed to update profile",
        )


class OnboardingPromptResponse(BaseModel):
    onboarding_prompted_at: datetime | None


@router.post("/api/users/onboarding/prompted")
async def mark_onboarding_prompted(
    user: dict = Depends(get_current_user),  # noqa: B008
) -> OnboardingPromptResponse:
    """Mark onboarding modal as shown for the current user."""
    try:
        prompted_at = datetime.now(timezone.utc)
        profile = await db.create_or_update_profile(
            user_id=user["id"],
            email=user["email"],
            onboarding_prompted_at=prompted_at,
        )
        return OnboardingPromptResponse(
            onboarding_prompted_at=profile.get("onboarding_prompted_at")
        )
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to mark onboarding as prompted",
            detail="Failed to update onboarding prompt state",
        )


@router.post("/api/users/avatar")
async def upload_user_avatar(
    file: UploadFile = File(...),  # noqa: B008
    user: dict = Depends(get_current_user),  # noqa: B008
) -> UploadAvatarResponse:
    """Upload and process a user avatar image."""
    try:
        file_bytes = await file.read()
        processed = process_avatar_upload(file_bytes)
        avatar_key = (
            f"{settings.avatar_storage_prefix}/{user['id']}/{uuid4().hex}{AVATAR_FILE_EXTENSION}"
        )

        await _storage.upload_object(
            settings.avatar_bucket_name,
            avatar_key,
            processed.content,
            "image/jpeg",
        )

        avatar_url = await _storage.create_signed_url(
            settings.avatar_bucket_name,
            avatar_key,
            AVATAR_SIGNED_URL_TTL_SECONDS,
        )

        return UploadAvatarResponse(avatar_path=avatar_key, avatar_url=avatar_url)

    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid avatar image") from exc
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to upload avatar",
            detail="Failed to upload avatar",
        )
