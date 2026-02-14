"""Best-effort Astro SEO path revalidation notifications."""

from __future__ import annotations

import asyncio
import logging
import os

import httpx

from apps.frontend.services.seo_url_service import to_absolute_url

logger = logging.getLogger(__name__)

ASTRO_REVALIDATE_DEFAULT_PATH = "/__astro/revalidate"
HTTP_STATUS_SUCCESS_MIN = 200
HTTP_STATUS_SUCCESS_MAX = 300


def _read_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Invalid %s=%r; using default=%s", name, raw, default)
        return default


def _read_float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning("Invalid %s=%r; using default=%s", name, raw, default)
        return default


def _is_enabled() -> bool:
    raw = os.getenv("ASTRO_REVALIDATE_ENABLED", "true").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _get_revalidate_endpoint() -> str:
    configured = os.getenv("ASTRO_REVALIDATE_URL", "").strip()
    if configured:
        return configured
    return to_absolute_url(ASTRO_REVALIDATE_DEFAULT_PATH)


async def _submit_with_retries(path: str) -> None:
    if not _is_enabled():
        return

    endpoint = _get_revalidate_endpoint()
    timeout_seconds = _read_float_env("ASTRO_REVALIDATE_TIMEOUT_SECONDS", 3.0)
    max_retries = max(1, _read_int_env("ASTRO_REVALIDATE_MAX_RETRIES", 2))
    token = os.getenv("ASTRO_REVALIDATE_TOKEN", "").strip()

    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload = {"path": path}

    for attempt in range(1, max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                response = await client.post(endpoint, json=payload, headers=headers)
            if HTTP_STATUS_SUCCESS_MIN <= response.status_code < HTTP_STATUS_SUCCESS_MAX:
                logger.info(
                    "Astro revalidate succeeded path=%s status=%s",
                    path,
                    response.status_code,
                )
                return
            logger.warning(
                "Astro revalidate failed attempt=%s/%s status=%s body=%s",
                attempt,
                max_retries,
                response.status_code,
                response.text[:300],
            )
        except Exception as exc:
            logger.warning(
                "Astro revalidate error attempt=%s/%s error=%s",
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
        logger.warning("Astro revalidate skipped (no running event loop) path=%s", normalized)
        return

    loop.create_task(_submit_with_retries(normalized))
