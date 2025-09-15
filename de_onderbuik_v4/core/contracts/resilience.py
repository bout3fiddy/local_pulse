# core/contracts/resilience.py

"""
Resilience contracts - circuit breakers and fallback strategies.
"""

from abc import ABC, abstractmethod
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Callable, Dict, Optional, TypeVar

T = TypeVar('T')

class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing recovery

@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5  # Failures before opening
    recovery_timeout: int = 60  # Seconds before half-open
    success_threshold: int = 3  # Successes to close from half-open

@dataclass
class CircuitBreakerStatus:
    """Current circuit breaker state."""
    state: CircuitState
    failure_count: int
    success_count: int
    last_failure_time: Optional[datetime]
    last_state_change: datetime
    total_requests: int
    total_failures: int

    @property
    def error_rate(self) -> float:
        """Calculate error rate."""
        if self.total_requests == 0:
            return 0.0
        return self.total_failures / self.total_requests

class CircuitBreaker(ABC):
    """Abstract circuit breaker contract."""

    @abstractmethod
    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        fallback: Optional[Callable[..., Awaitable[T]]] = None,
        correlation_id: str = "",
        *args,
        **kwargs
    ) -> T:
        """
        Execute function with circuit breaker protection.

        MUST check circuit state before execution.
        MUST track failures and successes.
        MUST use fallback when circuit is open.
        MUST transition states according to thresholds.
        """
        pass

    @abstractmethod
    def get_status(self) -> CircuitBreakerStatus:
        """Get current circuit state for monitoring."""
        pass

    @abstractmethod
    def reset(self) -> None:
        """Manually reset circuit breaker."""
        pass

class RateLimiter(ABC):
    """Abstract rate limiter contract."""

    @abstractmethod
    async def check_and_consume(
        self,
        key: str,  # User ID, IP, or session
        cost: int = 1,
        correlation_id: str = ""
    ) -> bool:
        """
        Check if request is allowed and consume tokens.

        MUST be atomic (check and consume in one operation).
        MUST handle distributed environments (ChromaDB-based).
        MUST track by multiple keys (user, IP, global).

        Returns: True if allowed, False if rate limited.
        """
        pass

    @abstractmethod
    async def get_remaining(
        self,
        key: str
    ) -> dict[str, Any]:
        """
        Get remaining quota.

        Returns: {
            "remaining": int,
            "reset_at": datetime,
            "limit": int
        }
        """
        pass
