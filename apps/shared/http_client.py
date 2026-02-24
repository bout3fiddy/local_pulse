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

from apps.shared.auth import get_gcp_identity_token

logger = logging.getLogger(__name__)


def get_gcp_auth_headers(target_url: str, *, require_auth: bool = True) -> dict[str, str]:
    """
    Get authentication headers for GCP service-to-service calls.

    @param target_url: Target service URL (used as audience for identity token)
    @return: Headers dict with Authorization if token available, empty dict otherwise
    """
    headers: dict[str, str] = {}
    token = get_gcp_identity_token(
        target_url,
        required_in_cloud_run=require_auth,
    )
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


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
    extra = context or {}
    extra["error_type"] = type(error).__name__

    if isinstance(error, httpx.RequestError):
        extra["error"] = str(error)
        log_msg = f"{operation}: request failed"
        getattr(logger, log_level)(log_msg, extra=extra)
        raise HttpRequestError(f"{operation}: {error}", original_error=error)

    if isinstance(error, httpx.HTTPStatusError):
        status_code = error.response.status_code
        extra["status_code"] = status_code
        log_msg = f"{operation}: returned error status {status_code}"
        getattr(logger, log_level)(log_msg, extra=extra)
        raise HttpStatusError(f"{operation}: HTTP {status_code}", status_code=status_code)

    # Unknown error type - log and re-raise
    extra["error"] = str(error)
    logger.error(f"{operation}: unexpected error", extra=extra, exc_info=True)
    raise
