"""
Resilience patterns for AI services.

Implements circuit breakers, fallbacks, and monitoring
following the Pragmatic Resilience Architect principles.

@module: resilience
@author: De Onderbuik v3 Team
"""

import time
import logging
from typing import Optional, Callable, Any, Dict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

logger = logging.getLogger(__name__)


class CircuitState(str, Enum):
    """Circuit breaker states."""
    CLOSED = "closed"  # Normal operation
    OPEN = "open"      # Failing, reject calls
    HALF_OPEN = "half_open"  # Testing recovery


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker behavior."""
    failure_threshold: int = 5  # Failures before opening
    recovery_timeout: int = 60  # Seconds before trying again
    expected_exception: type = Exception  # What exceptions to catch
    name: str = "circuit_breaker"


@dataclass
class CircuitBreakerStats:
    """Observable metrics for circuit breaker."""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0
    state_changes: list = field(default_factory=list)
    last_failure_time: Optional[datetime] = None
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        if self.total_calls == 0:
            return 1.0
        return self.successful_calls / self.total_calls


class CircuitBreaker:
    """
    Circuit breaker pattern implementation.
    
    Prevents cascading failures by stopping calls to failing services.
    Follows the Pragmatic Resilience Architect principle:
    "Resilience by Design: No Single Point of Failure"
    """
    
    def __init__(self, config: CircuitBreakerConfig):
        """Initialize circuit breaker with configuration."""
        self.config = config
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
        self.stats = CircuitBreakerStats()
        
        logger.info(f"🔌 Initialized {config.name} circuit breaker")
    
    def is_open(self) -> bool:
        """Check if circuit is open (rejecting calls)."""
        if self.state == CircuitState.OPEN:
            # Check if we should try half-open
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                self._log_state_change("OPEN -> HALF_OPEN (testing recovery)")
                return False
            return True
        return False
    
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Execute function with circuit breaker protection.
        
        @param func: Async function to call
        @param args: Positional arguments
        @param kwargs: Keyword arguments
        @return: Function result
        @raises: Original exception or CircuitOpenError
        """
        # Check if circuit is open
        if self.is_open():
            self.stats.rejected_calls += 1
            logger.warning(f"⛔ {self.config.name} circuit is OPEN, rejecting call")
            raise CircuitOpenError(f"{self.config.name} is unavailable")
        
        # Try to execute the function
        self.stats.total_calls += 1
        
        try:
            result = await func(*args, **kwargs)
            self._on_success()
            return result
            
        except self.config.expected_exception as e:
            self._on_failure()
            raise
    
    def _on_success(self):
        """Handle successful call."""
        self.stats.successful_calls += 1
        
        if self.state == CircuitState.HALF_OPEN:
            # Successful call in half-open state -> close circuit
            self.state = CircuitState.CLOSED
            self.failure_count = 0
            self._log_state_change("HALF_OPEN -> CLOSED (recovered)")
            logger.info(f"✅ {self.config.name} circuit recovered")
    
    def _on_failure(self):
        """Handle failed call."""
        self.stats.failed_calls += 1
        self.failure_count += 1
        self.last_failure_time = datetime.now()
        self.stats.last_failure_time = self.last_failure_time
        
        if self.state == CircuitState.HALF_OPEN:
            # Failed in half-open -> reopen
            self.state = CircuitState.OPEN
            self._log_state_change("HALF_OPEN -> OPEN (recovery failed)")
            logger.warning(f"🔴 {self.config.name} recovery failed, reopening circuit")
            
        elif self.failure_count >= self.config.failure_threshold:
            # Too many failures -> open circuit
            self.state = CircuitState.OPEN
            self._log_state_change(f"CLOSED -> OPEN (failures: {self.failure_count})")
            logger.error(f"🔴 {self.config.name} circuit OPENED after {self.failure_count} failures")
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to try recovery."""
        if not self.last_failure_time:
            return True
        
        time_since_failure = (datetime.now() - self.last_failure_time).total_seconds()
        return time_since_failure >= self.config.recovery_timeout
    
    def _log_state_change(self, change: str):
        """Log state change for observability."""
        self.stats.state_changes.append({
            "timestamp": datetime.now().isoformat(),
            "change": change
        })
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get observable statistics about circuit breaker.
        
        @return: Dictionary of metrics
        """
        return {
            "name": self.config.name,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "stats": {
                "total_calls": self.stats.total_calls,
                "successful_calls": self.stats.successful_calls,
                "failed_calls": self.stats.failed_calls,
                "rejected_calls": self.stats.rejected_calls,
                "success_rate": f"{self.stats.success_rate:.2%}",
                "last_failure": self.stats.last_failure_time.isoformat() if self.stats.last_failure_time else None,
                "recent_state_changes": self.stats.state_changes[-5:]  # Last 5 changes
            }
        }


class CircuitOpenError(Exception):
    """Raised when circuit breaker is open."""
    pass


class FallbackChain:
    """
    Implements fallback pattern with multiple strategies.
    
    Follows the principle: "Resilience by Design"
    """
    
    def __init__(self, name: str = "fallback_chain"):
        """Initialize fallback chain."""
        self.name = name
        self.strategies = []
        self.stats = {
            "primary_successes": 0,
            "fallback_uses": 0,
            "total_failures": 0
        }
    
    def add_fallback(self, func: Callable, description: str):
        """
        Add a fallback strategy.
        
        @param func: Fallback function
        @param description: Human-readable description
        """
        self.strategies.append((func, description))
        logger.info(f"➕ Added fallback: {description}")
    
    async def execute(self, primary_func: Callable, *args, **kwargs) -> Any:
        """
        Execute with fallback chain.
        
        @param primary_func: Primary function to try
        @param args: Arguments to pass
        @param kwargs: Keyword arguments
        @return: Result from primary or fallback
        """
        # Try primary
        try:
            result = await primary_func(*args, **kwargs)
            self.stats["primary_successes"] += 1
            return result
            
        except Exception as primary_error:
            logger.warning(f"⚠️ Primary function failed: {primary_error}")
            
            # Try fallbacks in order
            for fallback_func, description in self.strategies:
                try:
                    logger.info(f"🔄 Trying fallback: {description}")
                    result = await fallback_func(*args, **kwargs)
                    self.stats["fallback_uses"] += 1
                    logger.info(f"✅ Fallback succeeded: {description}")
                    return result
                    
                except Exception as fallback_error:
                    logger.warning(f"❌ Fallback failed: {description} - {fallback_error}")
                    continue
            
            # All fallbacks failed
            self.stats["total_failures"] += 1
            logger.error(f"💥 All fallbacks failed for {self.name}")
            raise primary_error
    
    def get_stats(self) -> Dict[str, Any]:
        """Get fallback chain statistics."""
        return {
            "name": self.name,
            "fallback_strategies": len(self.strategies),
            **self.stats
        }


# Global circuit breakers for different services
CIRCUIT_BREAKERS = {
    "openrouter": CircuitBreaker(CircuitBreakerConfig(
        name="openrouter",
        failure_threshold=3,
        recovery_timeout=30
    )),
    "openai_direct": CircuitBreaker(CircuitBreakerConfig(
        name="openai_direct", 
        failure_threshold=3,
        recovery_timeout=30
    )),
    "pinecone": CircuitBreaker(CircuitBreakerConfig(
        name="pinecone",
        failure_threshold=5,
        recovery_timeout=60
    ))
}


def get_circuit_breaker(service: str) -> CircuitBreaker:
    """Get or create circuit breaker for a service."""
    if service not in CIRCUIT_BREAKERS:
        CIRCUIT_BREAKERS[service] = CircuitBreaker(
            CircuitBreakerConfig(name=service)
        )
    return CIRCUIT_BREAKERS[service]


def get_all_circuit_stats() -> Dict[str, Any]:
    """Get statistics for all circuit breakers."""
    return {
        name: cb.get_stats()
        for name, cb in CIRCUIT_BREAKERS.items()
    }
