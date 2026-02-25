"""Shared query execution and payload validation helpers for provider services."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

TModel = TypeVar("TModel", bound=BaseModel)
TResult = TypeVar("TResult")


@dataclass(frozen=True)
class ProviderQueryExecutor:
    """Standardize provider query validation and exception mapping."""

    provider_name: str
    logger: logging.Logger
    response_error_cls: type[Exception]
    api_error_cls: type[Exception]

    def validate_response(
        self,
        model: type[TModel],
        payload: dict[str, Any],
        *,
        context: str,
    ) -> TModel:
        """Validate provider payloads with consistent schema error handling."""

        try:
            return model.model_validate(payload)
        except ValidationError as exc:
            self.logger.error(
                "%s response validation failed for %s: %s",
                self.provider_name,
                context,
                exc,
            )
            raise self.response_error_cls(
                f"{self.provider_name} response schema is invalid for {context}"
            ) from exc

    async def execute(
        self,
        *,
        operation: Callable[[], Awaitable[TResult]],
        context: str,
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
                self.logger.error(expected_log_template, exc)
            if expected_error_message:
                raise self.api_error_cls(expected_error_message.format(error=exc)) from exc
            raise self.api_error_cls(str(exc)) from exc
        except Exception as exc:
            if unexpected_log_template:
                self.logger.exception(unexpected_log_template, exc)
            else:
                self.logger.exception(
                    "Unexpected error during %s %s: %s",
                    self.provider_name,
                    context,
                    exc,
                )
            raise self.api_error_cls(unexpected_error_message.format(error=exc)) from exc
