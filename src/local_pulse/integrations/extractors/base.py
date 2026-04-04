"""
Base API Extractor - Abstract Base Class for External API Integration

Purpose:
    Provides a common foundation for all API extractors in the enrichment pipeline.
    Consolidates shared functionality like cost tracking, timeout handling, and
    error patterns to ensure consistency across Spotify, Google Places, and future extractors.

Design Principles:
    - DRY: Common patterns extracted to single location
    - OCP: New extractors can be added by subclassing without modifying existing code
    - DIP: Depends on abstractions (CostTracker interface) not concrete implementations
    - ISP: Minimal abstract interface that subclasses must implement

Usage:
    from local_pulse.integrations.extractors.base import (
        BaseAPIExtractor,
        DEFAULT_API_TIMEOUT_SECONDS,
    )

    class MyExtractor(BaseAPIExtractor):
        def __init__(self, api_key: str | None = None):
            super().__init__(
                provider=APIProvider.MY_PROVIDER,
                timeout=DEFAULT_API_TIMEOUT_SECONDS,
            )
            self.api_key = api_key or os.getenv("MY_API_KEY")

        def _validate_config(self) -> None:
            if not self.api_key:
                raise ConfigurationError("API key required")
"""

import logging
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import TracebackType
from typing import Any, TypeVar

from local_pulse.pipeline.metrics.cost_calculator_core import (
    APIProvider,
    CostCalculationError,
)
from local_pulse.pipeline.metrics.cost_tracker import CostTracker, get_global_cost_tracker

logger = logging.getLogger(__name__)

# Default timeout for API requests (in seconds)
DEFAULT_API_TIMEOUT_SECONDS = 30.0
TResult = TypeVar("TResult")


class ExtractorError(Exception):
    """Base exception for all extractor errors."""

    pass


class ConfigurationError(ExtractorError):
    """Raised when extractor configuration is invalid (missing API keys, etc.)."""

    pass


class APIRequestError(ExtractorError):
    """Raised when an API request fails (network, timeout, HTTP errors)."""

    pass


@dataclass(frozen=True)
class CostTrackingOutcome:
    """Explicit cost tracking outcome with degraded-state signaling."""

    cost: float | None
    status: str


@dataclass(frozen=True)
class TrackedOperationSpec:
    """Declarative cost-tracked operation policy."""

    operation: str
    api_calls: int = 1


class ExtractorCostTracker:
    """Helper for cost calculation and API call tracking."""

    def __init__(self, provider: APIProvider, cost_tracker: CostTracker) -> None:
        self._provider = provider
        self._cost_tracker = cost_tracker

    def track_api_call(
        self,
        *,
        operation: str,
        cost: float,
        duration_ms: float,
        success: bool,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        try:
            self._cost_tracker.track_api_call(
                provider=self._provider,
                cost=cost,
                metadata={"operation": operation, **(metadata or {})},
                duration_ms=duration_ms,
                success=success,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
        except (CostCalculationError, AttributeError) as exc:
            logger.warning("Failed to track %s API call cost: %s", self._provider, exc)

    def calculate_and_track(
        self,
        *,
        operation: str,
        cost_calculator: Any,
        response_time: float,
        api_calls: int = 1,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> CostTrackingOutcome:
        try:
            cost = cost_calculator(operation=operation, requests=api_calls)
            self.track_api_call(
                operation=operation,
                cost=cost,
                duration_ms=response_time * 1000,
                success=True,
                metadata=metadata,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            logger.info(
                "%s completed (cost: $%.6f, %.2fs)",
                operation,
                cost,
                response_time,
            )
            return CostTrackingOutcome(
                cost=cost,
                status="tracked",
            )
        except (CostCalculationError, AttributeError) as exc:
            logger.warning(
                "Failed to calculate %s %s cost: %s",
                self._provider.value,
                operation,
                exc,
            )
            return CostTrackingOutcome(
                cost=None,
                status="tracking_failed",
            )


class CostTrackingContext:
    """Context manager for timing and cost tracking of API operations."""

    def __init__(
        self,
        extractor: "BaseAPIExtractor",
        operation: str,
        cost_calculator: Any,
        *,
        api_calls: int = 1,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        self._extractor = extractor
        self._operation = operation
        self._cost_calculator = cost_calculator
        self.api_calls = api_calls
        self.metadata = metadata
        self.poster_id = poster_id
        self.run_id = run_id
        self.stage = stage
        self.cost: float | None = None
        self.tracking_status = "tracked"
        self._response_time: float | None = None
        self._start_time = 0.0

    def __enter__(self) -> "CostTrackingContext":
        self._start_time = time.time()
        return self

    def stop_timing(self) -> float:
        """
        Capture response time up to this point.

        @return: Response time in seconds
        @rtype: float
        """
        if self._response_time is None:
            self._response_time = time.time() - self._start_time
        return self._response_time

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> bool:
        if exc_type is not None:
            return False

        response_time = self._response_time
        if response_time is None:
            response_time = time.time() - self._start_time

        outcome = self._extractor.calculate_and_track_cost_with_status(
            operation=self._operation,
            cost_calculator=self._cost_calculator,
            response_time=response_time,
            api_calls=self.api_calls,
            metadata=self.metadata,
            poster_id=self.poster_id,
            run_id=self.run_id,
            stage=self.stage,
        )
        self.cost = outcome.cost
        self.tracking_status = outcome.status

        return False


class BaseAPIExtractor(ABC):
    """
    Abstract base class for external API extractors.

    Provides common functionality for:
    - Cost tracking and API call logging
    - Timeout configuration
    - Standardized error handling patterns

    Subclasses must implement:
    - _validate_config(): Validate that required configuration is present
    """

    def __init__(
        self,
        provider: APIProvider,
        timeout: float,
        cost_tracker: CostTracker | None = None,
    ) -> None:
        """
        Initialize base API extractor.

        @param provider: The API provider enum for cost tracking
        @type provider: APIProvider
        @param timeout: Request timeout in seconds
        @type timeout: float
        @param cost_tracker: Optional cost tracker (defaults to global tracker)
        @type cost_tracker: Optional[CostTracker]
        """
        self.provider = provider
        self.timeout = timeout
        self.cost_tracker = cost_tracker or get_global_cost_tracker()

        logger.debug(
            f"Initialized {self.__class__.__name__} with timeout={timeout}s, provider={provider}"
        )

    @abstractmethod
    def _validate_config(self) -> None:
        """
        Validate extractor configuration.

        Called after initialization to ensure all required settings are present.
        Subclasses should raise ConfigurationError if validation fails.

        @raises ConfigurationError: If required configuration is missing
        """
        pass

    def track_api_call(
        self,
        operation: str,
        cost: float,
        duration_ms: float,
        *,
        success: bool,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> None:
        """
        Track an API call for cost and performance monitoring.

        Safely wraps cost tracking to handle any tracker errors without
        interrupting the main extraction flow.

        @param operation: Name of the operation (e.g., "search", "get_details")
        @type operation: str
        @param cost: Calculated cost of the API call
        @type cost: float
        @param duration_ms: Duration of the call in milliseconds
        @type duration_ms: float
        @param success: Whether the call succeeded
        @type success: bool
        @param metadata: Additional metadata to log
        @type metadata: Optional[dict[str, Any]]
        @param poster_id: Poster ID for tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for tracking
        @type run_id: Optional[str]
        @param stage: Processing stage name
        @type stage: Optional[str]
        """
        try:
            self.cost_tracker.track_api_call(
                provider=self.provider,
                cost=cost,
                metadata={"operation": operation, **(metadata or {})},
                duration_ms=duration_ms,
                success=success,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
        except (CostCalculationError, AttributeError) as exc:
            logger.warning("Failed to track %s API call cost: %s", self.provider, exc)
        if success:
            logger.debug(
                f"{self.__class__.__name__} {operation} completed "
                f"(cost: ${cost:.6f}, {duration_ms:.0f}ms)"
            )

    def _cost_tracking_context(
        self,
        operation: str,
        cost_calculator: Any,
        *,
        api_calls: int = 1,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> CostTrackingContext:
        """
        Create a cost tracking context manager for an API operation.

        @param operation: Name of the operation
        @type operation: str
        @param cost_calculator: Callable that takes (operation, requests) and returns cost
        @type cost_calculator: Callable
        @param api_calls: Number of API calls made
        @type api_calls: int
        @param metadata: Additional metadata to log
        @type metadata: Optional[dict[str, Any]]
        @param poster_id: Poster ID for tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for tracking
        @type run_id: Optional[str]
        @param stage: Processing stage name
        @type stage: Optional[str]
        @return: Context manager that tracks cost on success
        @rtype: CostTrackingContext
        """
        return CostTrackingContext(
            extractor=self,
            operation=operation,
            cost_calculator=cost_calculator,
            api_calls=api_calls,
            metadata=metadata,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

    async def _run_tracked_operation(
        self,
        *,
        spec: TrackedOperationSpec,
        cost_calculator: Any,
        operation: Callable[[], Awaitable[TResult]],
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
        metadata_factory: Callable[[TResult], dict[str, Any] | None] | None = None,
        api_calls_factory: Callable[[TResult], int] | None = None,
    ) -> tuple[TResult, float]:
        """Run an async provider operation under one shared cost-tracking wrapper."""
        with self._cost_tracking_context(
            operation=spec.operation,
            cost_calculator=cost_calculator,
            api_calls=spec.api_calls,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        ) as cost_context:
            result = await operation()
            if api_calls_factory is not None:
                cost_context.api_calls = api_calls_factory(result)
            if metadata_factory is not None:
                cost_context.metadata = metadata_factory(result)
            response_time = cost_context.stop_timing()
        return result, response_time

    def calculate_and_track_cost_with_status(
        self,
        operation: str,
        cost_calculator: Any,
        response_time: float,
        *,
        api_calls: int = 1,
        metadata: dict[str, Any] | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> CostTrackingOutcome:
        """Calculate and track cost while returning explicit tracking status."""
        try:
            cost = cost_calculator(operation=operation, requests=api_calls)
            self.track_api_call(
                operation=operation,
                cost=cost,
                duration_ms=response_time * 1000,
                success=True,
                metadata=metadata,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            logger.info(
                "%s completed (cost: $%.6f, %.2fs)",
                operation,
                cost,
                response_time,
            )
            return CostTrackingOutcome(cost=cost, status="tracked")
        except (CostCalculationError, AttributeError) as exc:
            logger.warning(
                "Failed to calculate %s %s cost: %s",
                self.provider.value,
                operation,
                exc,
            )
            return CostTrackingOutcome(cost=None, status="tracking_failed")
