"""Shared query execution and payload validation helpers for provider services."""

import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

TModel = TypeVar("TModel", bound=BaseModel)
TResult = TypeVar("TResult")


def validate_response(
    model: type[TModel],
    payload: dict[str, Any],
    *,
    context: str,
    provider_name: str,
    logger: logging.Logger,
    response_error_cls: type[Exception],
) -> TModel:
    """Validate provider payloads with consistent schema error handling."""
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        logger.error(
            "%s response validation failed for %s: %s",
            provider_name,
            context,
            exc,
        )
        raise response_error_cls(
            f"{provider_name} response schema is invalid for {context}"
        ) from exc


async def execute_query(
    *,
    operation: Callable[[], Awaitable[TResult]],
    context: str,
    provider_name: str,
    logger: logging.Logger,
    api_error_cls: type[Exception],
    expected_exceptions: tuple[type[Exception], ...] = (),
    expected_log_template: str | None = None,
    expected_error_message: str | None = None,
    pass_through: tuple[type[Exception], ...] = (),
    unexpected_error_message: str,
    unexpected_log_template: str | None = None,
) -> TResult:
    """
    Execute provider operations with centralized exception policy.

    - `pass_through`: exceptions re-raised without wrapping
    - `expected_exceptions`: mapped to provider API error with optional error-level log
    - all other exceptions: mapped to provider API error with exception-level log
    """
    try:
        return await operation()
    except pass_through:
        raise
    except expected_exceptions as exc:
        if expected_log_template:
            logger.error(expected_log_template, exc)
        if expected_error_message:
            raise api_error_cls(expected_error_message.format(error=exc)) from exc
        raise api_error_cls(str(exc)) from exc
    except Exception as exc:
        if unexpected_log_template:
            logger.exception(unexpected_log_template, exc)
        else:
            logger.exception(
                "Unexpected error during %s %s: %s",
                provider_name,
                context,
                exc,
            )
        raise api_error_cls(unexpected_error_message.format(error=exc)) from exc
