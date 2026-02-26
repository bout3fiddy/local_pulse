"""Tests for shared provider query executor primitives."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pydantic import BaseModel

from local_pulse.pipeline.enrichment.extractors.provider_query_executor import ProviderQueryExecutor


class _DummyApiError(Exception):
    pass


class _DummyResponseError(Exception):
    pass


class _PassthroughError(Exception):
    pass


class _DummyPayload(BaseModel):
    value: int


@pytest.fixture
def executor() -> tuple[ProviderQueryExecutor, MagicMock]:
    logger = MagicMock()
    query_executor = ProviderQueryExecutor(
        provider_name="DummyProvider",
        logger=logger,
        response_error_cls=_DummyResponseError,
        api_error_cls=_DummyApiError,
    )
    return query_executor, logger


def test_validate_response_returns_model(executor: tuple[ProviderQueryExecutor, MagicMock]) -> None:
    query_executor, _logger = executor
    payload = query_executor.validate_response(
        _DummyPayload,
        {"value": 12},
        context="payload validation",
    )
    assert payload.value == 12


def test_validate_response_raises_response_error(
    executor: tuple[ProviderQueryExecutor, MagicMock],
) -> None:
    query_executor, logger = executor
    with pytest.raises(_DummyResponseError) as exc_info:
        query_executor.validate_response(
            _DummyPayload,
            {"value": "invalid"},
            context="payload validation",
        )
    assert "DummyProvider response schema is invalid for payload validation" in str(exc_info.value)
    logger.error.assert_called_once()


@pytest.mark.asyncio
async def test_execute_maps_expected_exception(
    executor: tuple[ProviderQueryExecutor, MagicMock],
) -> None:
    query_executor, logger = executor

    async def _raise_expected() -> None:
        raise RuntimeError("boom")

    with pytest.raises(_DummyApiError) as exc_info:
        await query_executor.execute(
            operation=_raise_expected,
            context="expected",
            expected_exceptions=(RuntimeError,),
            expected_log_template="Expected failure: %s",
            expected_error_message="Mapped error: {error}",
            unexpected_error_message="Unexpected error: {error}",
        )

    assert str(exc_info.value) == "Mapped error: boom"
    logger.error.assert_called_once()
    logger.exception.assert_not_called()


@pytest.mark.asyncio
async def test_execute_passes_through_configured_exceptions(
    executor: tuple[ProviderQueryExecutor, MagicMock],
) -> None:
    query_executor, logger = executor

    async def _raise_passthrough() -> None:
        raise _PassthroughError("passthrough")

    with pytest.raises(_PassthroughError):
        await query_executor.execute(
            operation=_raise_passthrough,
            context="passthrough",
            pass_through=(_PassthroughError,),
            unexpected_error_message="Unexpected error: {error}",
        )

    logger.error.assert_not_called()
    logger.exception.assert_not_called()


@pytest.mark.asyncio
async def test_execute_wraps_unexpected_exception(
    executor: tuple[ProviderQueryExecutor, MagicMock],
) -> None:
    query_executor, logger = executor

    async def _raise_unexpected() -> None:
        raise ValueError("bad")

    with pytest.raises(_DummyApiError) as exc_info:
        await query_executor.execute(
            operation=_raise_unexpected,
            context="unexpected",
            unexpected_error_message="Unexpected error: {error}",
            unexpected_log_template="Unexpected failure: %s",
        )

    assert str(exc_info.value) == "Unexpected error: bad"
    logger.exception.assert_called_once()
