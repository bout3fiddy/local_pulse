"""Tests for frontend error response helpers."""

import logging

import pytest
from fastapi import HTTPException

from local_pulse.public_runtime.api.error_responses import raise_internal_error


def test_raise_internal_error_returns_generic_http_500() -> None:
    logger = logging.getLogger("test")
    with pytest.raises(HTTPException) as exc_info:
        raise_internal_error(
            logger=logger,
            exc=RuntimeError("boom"),
            log_message="Failed to do thing",
            detail="Failed to do thing",
        )

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to do thing"
