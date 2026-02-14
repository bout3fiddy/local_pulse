"""Best-effort revalidation notifications for the SolidStart SEO service."""

from __future__ import annotations

import asyncio
import logging

import httpx

from apps.frontend.config import get_settings
from apps.frontend.services.seo_url_service import to_absolute_url

logger = logging.getLogger(__name__)

HTTP_STATUS_SUCCESS_MIN = 200
HTTP_STATUS_SUCCESS_MAX = 300
DEFAULT_REVALIDATE_PATH = "/__seo/revalidate"


def _is_enabled() -> bool:
    settings = get_settings()
    return settings.seo_site_revalidate_enabled


async def _submit_with_retries(path: str) -> None:
    settings = get_settings()
    if not settings.seo_site_revalidate_enabled:
        return

    endpoint = settings.seo_site_revalidate_url.strip() or to_absolute_url(DEFAULT_REVALIDATE_PATH)

    token = settings.seo_site_revalidate_token.strip()
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload = {"path": path}
    max_retries = max(1, settings.seo_site_revalidate_max_retries)
    timeout_seconds = settings.seo_site_revalidate_timeout_seconds

    for attempt in range(1, max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(endpoint, json=payload, headers=headers)
            if HTTP_STATUS_SUCCESS_MIN <= response.status_code < HTTP_STATUS_SUCCESS_MAX:
                logger.info(
                    "SEO revalidate succeeded path=%s status=%s",
                    path,
                    response.status_code,
                )
                return
            logger.warning(
                "SEO revalidate failed attempt=%s/%s status=%s body=%s",
                attempt,
                max_retries,
                response.status_code,
                response.text[:300],
            )
        except Exception as exc:
            logger.warning(
                "SEO revalidate error attempt=%s/%s error=%s",
                attempt,
                max_retries,
                exc,
            )

        if attempt < max_retries:
            await asyncio.sleep(min(2 ** (attempt - 1), 2))


def notify_path_revalidated(path: str) -> None:
    """Fire-and-forget revalidation for a canonical site-relative path."""
    normalized = path.strip()
    if not normalized or not _is_enabled():
        return

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning("SEO revalidate skipped (no running event loop) path=%s", normalized)
        return

    loop.create_task(_submit_with_retries(normalized))
