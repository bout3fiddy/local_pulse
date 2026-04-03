"""
Shared HTTP client utilities for service calls.

Provides reusable functions for:
- Creating HTTP clients
- Uploading files via multipart POST
- Handling HTTP exceptions with consistent logging
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

logger = logging.getLogger(__name__)


@asynccontextmanager
async def async_http_client(
    *,
    timeout: float | httpx.Timeout | None = None,
    follow_redirects: bool = True,
) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=follow_redirects) as client:
        yield client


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
    """Handle HTTP errors with consistent logging.

    @param error: The caught exception (httpx.RequestError or httpx.HTTPStatusError)
    @param operation: Description of the operation that failed (for logging)
    @param context: Additional context to include in log extra dict
    @param log_level: Logging level ("warning", "error", "info")
    @raises HttpRequestError: For network/connection errors
    @raises HttpStatusError: For HTTP status errors
    """
    extra = {**(context or {}), "error_type": type(error).__name__}
    log = getattr(logger, log_level)

    if isinstance(error, httpx.HTTPStatusError):
        status_code = error.response.status_code
        log(
            "%s: returned error status %s",
            operation,
            status_code,
            extra={**extra, "status_code": status_code},
        )
        raise HttpStatusError(
            f"{operation}: HTTP {status_code}", status_code=status_code
        ) from error

    if isinstance(error, httpx.RequestError):
        log(
            "%s: request failed",
            operation,
            extra={**extra, "error": str(error)},
        )
        raise HttpRequestError(
            f"{operation}: {error}", original_error=error
        ) from error

    # Unknown error type - log and re-raise
    logger.error(
        "%s: unexpected error", operation, extra={**extra, "error": str(error)}, exc_info=True
    )
    raise
