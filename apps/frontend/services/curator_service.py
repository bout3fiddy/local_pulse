"""Helpers for curator attribution data."""

from __future__ import annotations

import asyncio
import logging

from apps.frontend.models import CuratorProfile
from apps.shared.constants import AVATAR_SIGNED_URL_TTL_SECONDS
from apps.shared.settings import settings
from apps.shared.supabase_client import create_signed_storage_url

logger = logging.getLogger(__name__)


async def resolve_curator_avatar_urls(curators: list[CuratorProfile]) -> None:
    """Populate avatar_url with signed URLs when needed."""
    if not curators:
        return

    async def _sign_avatar(curator: CuratorProfile) -> str | None:
        avatar_path = curator.avatar_url
        if not avatar_path or str(avatar_path).startswith("http"):
            return None
        return await create_signed_storage_url(
            settings.avatar_bucket_name,
            avatar_path,
            AVATAR_SIGNED_URL_TTL_SECONDS,
        )

    tasks = [_sign_avatar(curator) for curator in curators]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    for curator, result in zip(curators, results, strict=False):
        if isinstance(result, Exception):
            logger.warning("Failed to sign curator avatar: %s", result)
            continue
        if result:
            curator.avatar_url = result


__all__ = ["resolve_curator_avatar_urls"]
