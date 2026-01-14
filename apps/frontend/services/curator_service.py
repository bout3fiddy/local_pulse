"""Helpers for curator attribution data."""

from __future__ import annotations

import logging

from apps.frontend.models import CuratorProfile
from apps.shared.constants import AVATAR_SIGNED_URL_TTL_SECONDS
from apps.shared.settings import settings
from apps.shared.supabase_client import create_signed_storage_url

logger = logging.getLogger(__name__)


async def resolve_curator_avatar_urls(curator: CuratorProfile | None) -> None:
    """Populate avatar_url with a signed URL when needed."""
    if curator is None:
        return

    avatar_path = curator.avatar_url
    if not avatar_path or str(avatar_path).startswith("http"):
        return

    try:
        signed_url = await create_signed_storage_url(
            settings.avatar_bucket_name,
            avatar_path,
            AVATAR_SIGNED_URL_TTL_SECONDS,
        )
    except Exception as exc:
        logger.warning("Failed to sign curator avatar: %s", exc)
        return

    if signed_url:
        curator.avatar_url = signed_url


__all__ = ["resolve_curator_avatar_urls"]
