"""IndexNow publish notification helpers."""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

import httpx

from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.services.seo_url_service import to_absolute_url

logger = logging.getLogger(__name__)
settings = get_settings()

INDEXNOW_DEFAULT_ENDPOINT = "https://api.indexnow.org/indexnow"
INDEXNOW_KEY_PATH = "/indexnow-key.txt"
HTTP_STATUS_SUCCESS_MIN = 200
HTTP_STATUS_SUCCESS_MAX = 300


@dataclass(frozen=True)
class IndexNowConfig:
    """Runtime configuration for IndexNow submit operations."""

    endpoint: str
    timeout_seconds: float
    max_retries: int
    host: str
    key: str
    key_location_url: str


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


def get_indexnow_key() -> str | None:
    """Return configured IndexNow key, if present."""
    raw = os.getenv("INDEXNOW_KEY", "")
    key = raw.strip()
    return key or None


def get_indexnow_key_path() -> str:
    """Return key file path for verification URL."""
    configured = os.getenv("INDEXNOW_KEY_PATH", INDEXNOW_KEY_PATH).strip()
    if not configured:
        return INDEXNOW_KEY_PATH
    return configured if configured.startswith("/") else f"/{configured}"


def get_indexnow_key_location_url() -> str:
    """Return absolute key verification URL."""
    configured = os.getenv("INDEXNOW_KEY_LOCATION", "").strip()
    if configured:
        return configured
    return to_absolute_url(get_indexnow_key_path())


def _get_site_host() -> str | None:
    host = urlparse(settings.site_url).hostname
    if host and host.strip():
        return host.strip()
    logger.warning("IndexNow disabled: invalid SITE_URL host (%s)", settings.site_url)
    return None


def _is_indexnow_enabled() -> bool:
    return bool(get_indexnow_key()) and bool(_get_site_host())


def _log_submit_task_result(task: asyncio.Task[Any], *, url: str) -> None:
    try:
        task.result()
    except Exception as exc:  # pragma: no cover - callback safety
        logger.error("IndexNow notify failed for url=%s: %s", url, exc, exc_info=True)


def _resolve_indexnow_config() -> IndexNowConfig | None:
    key = get_indexnow_key()
    host = _get_site_host()
    if not key or not host:
        return None

    configured_endpoint = os.getenv("INDEXNOW_ENDPOINT", INDEXNOW_DEFAULT_ENDPOINT).strip()
    endpoint = configured_endpoint or INDEXNOW_DEFAULT_ENDPOINT
    timeout_seconds = _read_float_env("INDEXNOW_TIMEOUT_SECONDS", 5.0)
    max_retries = max(1, _read_int_env("INDEXNOW_MAX_RETRIES", 3))
    key_location_url = get_indexnow_key_location_url()
    return IndexNowConfig(
        endpoint=endpoint,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        host=host,
        key=key,
        key_location_url=key_location_url,
    )


def _build_submit_payload(*, urls: list[str], config: IndexNowConfig) -> dict[str, Any]:
    return {
        "host": config.host,
        "key": config.key,
        "keyLocation": config.key_location_url,
        "urlList": urls,
    }


def _retry_delay_seconds(attempt: int) -> int:
    return min(2 ** (attempt - 1), 4)


async def _post_with_retries(
    *,
    client: httpx.AsyncClient,
    config: IndexNowConfig,
    payload: dict[str, Any],
    url_count: int,
) -> None:
    last_error: Exception | None = None
    last_status: int | None = None

    for attempt in range(1, config.max_retries + 1):
        try:
            response = await client.post(config.endpoint, json=payload)
            if HTTP_STATUS_SUCCESS_MIN <= response.status_code < HTTP_STATUS_SUCCESS_MAX:
                logger.info(
                    "IndexNow submit succeeded urls=%s status=%s",
                    url_count,
                    response.status_code,
                )
                return
            last_status = response.status_code
            logger.warning(
                "IndexNow submit failed attempt=%s/%s status=%s body=%s",
                attempt,
                config.max_retries,
                response.status_code,
                response.text[:300],
            )
        except Exception as exc:
            last_error = exc
            logger.warning(
                "IndexNow submit error attempt=%s/%s error=%s",
                attempt,
                config.max_retries,
                exc,
            )

        if attempt < config.max_retries:
            await asyncio.sleep(_retry_delay_seconds(attempt))

    if last_error is not None:
        raise RuntimeError(
            f"IndexNow submit failed after {config.max_retries} attempts due to request errors"
        ) from last_error

    raise RuntimeError(
        f"IndexNow submit failed after {config.max_retries} attempts with last_status={last_status}"
    )


async def _submit_with_retries(urls: list[str]) -> None:
    config = _resolve_indexnow_config()
    if config is None:
        return

    payload = _build_submit_payload(urls=urls, config=config)
    async with httpx.AsyncClient(timeout=config.timeout_seconds) as client:
        await _post_with_retries(
            client=client,
            config=config,
            payload=payload,
            url_count=len(urls),
        )


def notify_url_published(url: str) -> None:
    """Fire-and-forget publish notification for IndexNow-enabled engines."""
    normalized = url.strip()
    if not normalized or not _is_indexnow_enabled():
        return

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        logger.warning("IndexNow notify skipped (no running event loop) url=%s", normalized)
        return

    task = loop.create_task(_submit_with_retries([normalized]))
    task.add_done_callback(lambda done: _log_submit_task_result(done, url=normalized))


def notify_path_published(path: str) -> None:
    """Notify publish for a canonical site-relative path."""
    notify_url_published(to_absolute_url(path))
