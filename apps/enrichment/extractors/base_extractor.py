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
    from apps.enrichment.extractors.base_extractor import (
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
from typing import Any, Optional

from apps.enrichment.utils.cost_calculator import (
    APIProvider,
    CostCalculationError,
    CostTracker,
    get_global_cost_tracker,
)

logger = logging.getLogger(__name__)

# Default timeout for API requests (in seconds)
DEFAULT_API_TIMEOUT_SECONDS = 30.0


class ExtractorError(Exception):
    """Base exception for all extractor errors."""

    pass


class ConfigurationError(ExtractorError):
    """Raised when extractor configuration is invalid (missing API keys, etc.)."""

    pass


class APIRequestError(ExtractorError):
    """Raised when an API request fails (network, timeout, HTTP errors)."""

    pass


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
        cost_tracker: Optional[CostTracker] = None,
    ):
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
        metadata: Optional[dict[str, Any]] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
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
            if success:
                logger.debug(
                    f"{self.__class__.__name__} {operation} completed "
                    f"(cost: ${cost:.6f}, {duration_ms:.0f}ms)"
                )
        except (CostCalculationError, AttributeError) as e:
            logger.warning(f"Failed to track {self.__class__.__name__} API call cost: {e}")

    def _log_operation_start(self, operation: str, **context: Any) -> float:
        """
        Log the start of an operation and return the start time.

        @param operation: Name of the operation
        @type operation: str
        @param context: Additional context to log
        @return: Start time for duration calculation
        @rtype: float
        """
        logger.info(f"Starting {operation}", extra=context)
        return time.time()

    def _calculate_duration_ms(self, start_time: float) -> float:
        """
        Calculate duration in milliseconds since start time.

        @param start_time: Start time from time.time()
        @type start_time: float
        @return: Duration in milliseconds
        @rtype: float
        """
        return (time.time() - start_time) * 1000

    def calculate_and_track_cost(
        self,
        operation: str,
        cost_calculator: Any,
        response_time: float,
        *,
        api_calls: int = 1,
        metadata: Optional[dict[str, Any]] = None,
        poster_id: Optional[str] = None,
        run_id: Optional[str] = None,
        stage: Optional[str] = None,
    ) -> Optional[float]:
        """
        Calculate cost and track API call in one operation.

        Handles all error handling for cost calculation and tracking,
        preventing duplication across extractor methods.

        @param operation: Name of the operation (e.g., "search", "artist_details")
        @type operation: str
        @param cost_calculator: Callable that takes (operation, requests) and returns cost
        @type cost_calculator: Callable
        @param response_time: Response time in seconds
        @type response_time: float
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
        @return: The calculated cost, or None if calculation failed
        @rtype: Optional[float]
        """
        try:
            cost = cost_calculator(operation=operation, requests=api_calls)

            self.cost_tracker.track_api_call(
                provider=self.provider,
                cost=cost,
                metadata={"operation": operation, **(metadata or {})},
                duration_ms=response_time * 1000,
                success=True,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )

            logger.info(f"{operation} completed (cost: ${cost:.6f}, {response_time:.2f}s)")
            return cost

        except (CostCalculationError, AttributeError) as e:
            logger.warning(f"Failed to calculate {self.provider.value} {operation} cost: {e}")
            return None
