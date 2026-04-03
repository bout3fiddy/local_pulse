"""Tests for shared provider query executor primitives."""


from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from local_pulse.pipeline.enrichment.extractors.provider_query_executor import (
    execute_query,
    validate_response,
)


class _DummyApiError(Exception):
    pass


class _DummyResponseError(Exception):
    pass


class _PassthroughError(Exception):
    pass


class _DummyPayload(BaseModel):
    value: int


@pytest.fixture
def mock_logger() -> MagicMock:
    return MagicMock()


def test_validate_response_returns_model(mock_logger: MagicMock) -> None:
    payload = validate_response(
        _DummyPayload,
        {"value": 12},
        context="payload validation",
        provider_name="DummyProvider",
        logger=mock_logger,
        response_error_cls=_DummyResponseError,
    )
    assert payload.value == 12


def test_validate_response_raises_response_error(mock_logger: MagicMock) -> None:
    with pytest.raises(_DummyResponseError) as exc_info:
        validate_response(
            _DummyPayload,
            {"value": "invalid"},
            context="payload validation",
            provider_name="DummyProvider",
            logger=mock_logger,
            response_error_cls=_DummyResponseError,
        )
    assert "DummyProvider response schema is invalid for payload validation" in str(exc_info.value)
    mock_logger.error.assert_called_once()


@pytest.mark.asyncio
async def test_execute_maps_expected_exception(mock_logger: MagicMock) -> None:
    async def _raise_expected() -> None:
        raise RuntimeError("boom")

    with pytest.raises(_DummyApiError) as exc_info:
        await execute_query(
            operation=_raise_expected,
            context="expected",
            provider_name="DummyProvider",
            logger=mock_logger,
            api_error_cls=_DummyApiError,
            expected_exceptions=(RuntimeError,),
            expected_log_template="Expected failure: %s",
            expected_error_message="Mapped error: {error}",
            unexpected_error_message="Unexpected error: {error}",
        )

    assert str(exc_info.value) == "Mapped error: boom"
    mock_logger.error.assert_called_once()
    mock_logger.exception.assert_not_called()


@pytest.mark.asyncio
async def test_execute_passes_through_configured_exceptions(mock_logger: MagicMock) -> None:
    async def _raise_passthrough() -> None:
        raise _PassthroughError("passthrough")

    with pytest.raises(_PassthroughError):
        await execute_query(
            operation=_raise_passthrough,
            context="passthrough",
            provider_name="DummyProvider",
            logger=mock_logger,
            api_error_cls=_DummyApiError,
            pass_through=(_PassthroughError,),
            unexpected_error_message="Unexpected error: {error}",
        )

    mock_logger.error.assert_not_called()
    mock_logger.exception.assert_not_called()


@pytest.mark.asyncio
async def test_execute_wraps_unexpected_exception(mock_logger: MagicMock) -> None:
    async def _raise_unexpected() -> None:
        raise ValueError("bad")

    with pytest.raises(_DummyApiError) as exc_info:
        await execute_query(
            operation=_raise_unexpected,
            context="unexpected",
            provider_name="DummyProvider",
            logger=mock_logger,
            api_error_cls=_DummyApiError,
            unexpected_error_message="Unexpected error: {error}",
            unexpected_log_template="Unexpected failure: %s",
        )

    assert str(exc_info.value) == "Unexpected error: bad"
    mock_logger.exception.assert_called_once()
