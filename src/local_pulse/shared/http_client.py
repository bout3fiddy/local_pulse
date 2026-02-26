"""
Shared HTTP client utilities for GCP-authenticated service calls.

Provides reusable functions for:
- Creating HTTP clients with GCP identity token authentication
- Uploading files with authentication headers
- Handling HTTP exceptions with consistent logging
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from local_pulse.shared.auth import get_gcp_identity_token
from local_pulse.shared.gcp_auth import build_authorization_header

logger = logging.getLogger(__name__)


def get_gcp_auth_headers(target_url: str, *, require_auth: bool = True) -> dict[str, str]:
    """
    Get authentication headers for GCP service-to-service calls.

    @param target_url: Target service URL (used as audience for identity token)
    @return: Headers dict with Authorization if token available, empty dict otherwise
    """
    token = get_gcp_identity_token(
        target_url,
        required_in_cloud_run=require_auth,
    )
    if not token:
        return {}
    return build_authorization_header(token)


@asynccontextmanager
async def async_http_client(
    *,
    timeout: float | httpx.Timeout | None = None,
    follow_redirects: bool = True,
) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=follow_redirects) as client:
        yield client


async def upload_file_with_auth(
    client: httpx.AsyncClient,
    url: str,
    file_content: bytes,
    filename: str = "file",
    content_type: str = "application/octet-stream",
    target_url: str | None = None,
    params: dict[str, Any] | None = None,
    *,
    require_auth: bool = True,
) -> httpx.Response:
    """
    Upload a file to a URL with GCP authentication headers.

    @param client: httpx AsyncClient instance
    @param url: Full URL to POST to
    @param file_content: File content as bytes
    @param filename: Filename for multipart form
    @param content_type: MIME type of the file
    @param target_url: Target URL for auth token audience (defaults to url)
    @return: httpx Response object
    """
    auth_url = target_url or url.rsplit("/", 1)[0]  # Use base URL for auth
    headers = get_gcp_auth_headers(auth_url, require_auth=require_auth)
    files = {"file": (filename, file_content, content_type)}
    return await client.post(url, files=files, headers=headers, params=params)


class HttpRequestError(Exception):
    """Raised when an HTTP request fails due to network/connection issues."""

    def __init__(self, message: str, original_error: Exception | None = None) -> None:
        super().__init__(message)
        self.original_error = original_error


class HttpStatusError(Exception):
    """Raised when an HTTP request returns a non-2xx status code."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def _log_http_error(*, level: str, message: str, extra: dict[str, Any]) -> None:
    getattr(logger, level)(message, extra=extra)


def _translate_request_error(
    *,
    error: httpx.RequestError,
    operation: str,
    log_level: str,
    extra: dict[str, Any],
) -> HttpRequestError:
    enriched = {**extra, "error": str(error)}
    _log_http_error(
        level=log_level,
        message=f"{operation}: request failed",
        extra=enriched,
    )
    return HttpRequestError(f"{operation}: {error}", original_error=error)


def _translate_status_error(
    *,
    error: httpx.HTTPStatusError,
    operation: str,
    log_level: str,
    extra: dict[str, Any],
) -> HttpStatusError:
    status_code = error.response.status_code
    enriched = {**extra, "status_code": status_code}
    _log_http_error(
        level=log_level,
        message=f"{operation}: returned error status {status_code}",
        extra=enriched,
    )
    return HttpStatusError(f"{operation}: HTTP {status_code}", status_code=status_code)


HTTP_ERROR_STRATEGY_MAP = (
    (httpx.RequestError, _translate_request_error),
    (httpx.HTTPStatusError, _translate_status_error),
)


def handle_http_error(
    error: Exception,
    operation: str,
    context: dict[str, Any] | None = None,
    log_level: str = "warning",
) -> None:
    """
    Handle HTTP errors with consistent logging.

    @param error: The caught exception (httpx.RequestError or httpx.HTTPStatusError)
    @param operation: Description of the operation that failed (for logging)
    @param context: Additional context to include in log extra dict
    @param log_level: Logging level ("warning", "error", "info")
    @raises HttpRequestError: For network/connection errors
    @raises HttpStatusError: For HTTP status errors
    """
    extra = {**(context or {}), "error_type": type(error).__name__}

    for error_type, translator in HTTP_ERROR_STRATEGY_MAP:
        if isinstance(error, error_type):
            translated_error = translator(
                error=error,
                operation=operation,
                log_level=log_level,
                extra=extra,
            )
            raise translated_error from error

    # Unknown error type - log and re-raise
    extra["error"] = str(error)
    logger.error(f"{operation}: unexpected error", extra=extra, exc_info=True)
    raise
