"""Shared error response helpers for frontend API routes."""

from __future__ import annotations

import logging
from typing import NoReturn

from fastapi import HTTPException


def raise_internal_error(
    *,
    logger: logging.Logger,
    exc: Exception,
    log_message: str,
    detail: str,
) -> NoReturn:
    """Log and raise a generic 500 error without leaking internals."""
    logger.error("%s: %s", log_message, exc, exc_info=True)
    raise HTTPException(status_code=500, detail=detail) from exc
