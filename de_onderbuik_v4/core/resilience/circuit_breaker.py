# core/resilience/circuit_breaker.py

"""
Circuit Breaker Implementation - External Service Protection

Purpose:
    Implement the circuit breaker pattern to prevent cascade failures
    and enable graceful degradation when external services fail.

Critical Components:
    - CircuitBreaker: Main circuit breaker implementation
    - CircuitState: Three-state enum (CLOSED, OPEN, HALF_OPEN)
    - CircuitBreakerConfig: Configuration for thresholds and timeouts
    - CircuitBreakerStats: Monitoring and metrics collection

Navigation Guide:
    1. Start with CircuitState enum to understand the states
    2. Review CircuitBreakerConfig for tuning parameters
    3. Examine CircuitBreaker.call() for the main execution flow
    4. Check monitoring via get_stats() method

Design Decisions:
    - Async-first design for non-blocking operation
    - Configurable thresholds per service type
    - Built-in monitoring and statistics
    - Supports both sync and async fallback functions

Dependencies:
    - asyncio for async operations
    - No external dependencies (follows "dependencies are liabilities")

Example Usage:
    ```python
    circuit = CircuitBreaker("external_api", CircuitBreakerConfig(
        failure_threshold=3,
        recovery_timeout=60
    ))
    
    result = await circuit.call(
        external_api_call,
        fallback=use_cached_data,
        correlation_id="req-123"
    )
    ```
"""

import asyncio
import time
from typing import Callable, Any, Optional, Dict
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)

class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, blocking requests
    HALF_OPEN = "half_open"  # Testing if service recovered

@dataclass
class CircuitBreakerConfig:
    """Circuit breaker configuration."""
    failure_threshold: int = 5      # Failures before opening
    recovery_timeout: int = 60      # Seconds before trying half-open
    success_threshold: int = 3      # Successes to close from half-open
    timeout: float = 5.0           # Request timeout

class CircuitBreaker:
    """
    Circuit breaker for protecting external service calls.
    
    Implements the three-state pattern with configurable thresholds.
    Thread-safe and supports async operations.
    """

    def __init__(self, name: str, config: CircuitBreakerConfig):
        self.name = name
        self.config = config
        self.state = CircuitState.CLOSED
        self.last_failure_time = 0
        self.consecutive_failures = 0
        self.consecutive_successes = 0
        self._lock = asyncio.Lock()
        
        # Statistics
        self.stats = {
            "total_requests": 0,
            "failures": 0,
            "successes": 0,
            "state_changes": 0
        }

    async def call(
        self,
        func: Callable,
        *args,
        fallback: Optional[Callable] = None,
        correlation_id: str = "",
        **kwargs
    ) -> Any:
        """Execute function with circuit breaker protection."""
        
        async with self._lock:
            self.stats["total_requests"] += 1
            
            # Check state transitions
            await self._check_state_transitions(correlation_id)
            
            # Handle open circuit
            if self.state == CircuitState.OPEN:
                if fallback:
                    logger.warning(
                        f"Circuit {self.name} OPEN, using fallback",
                        extra={"correlation_id": correlation_id}
                    )
                    return await self._execute_fallback(fallback, *args, **kwargs)
                raise CircuitBreakerOpenError(f"Circuit {self.name} is OPEN")
            
            # Execute the function
            try:
                result = await asyncio.wait_for(
                    self._execute_function(func, *args, **kwargs),
                    timeout=self.config.timeout
                )
                await self._record_success(correlation_id)
                return result
                
            except Exception as e:
                await self._record_failure(e, correlation_id)
                if fallback:
                    return await self._execute_fallback(fallback, *args, **kwargs)
                raise
    
    async def _check_state_transitions(self, correlation_id: str):
        """Check and perform state transitions."""
        if self.state == CircuitState.CLOSED:
            if self.consecutive_failures >= self.config.failure_threshold:
                self.state = CircuitState.OPEN
                self.stats["state_changes"] += 1
                logger.error(
                    f"Circuit {self.name} OPENED",
                    extra={"correlation_id": correlation_id}
                )
        
        elif self.state == CircuitState.OPEN:
            if time.time() - self.last_failure_time >= self.config.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.stats["state_changes"] += 1
                logger.info(
                    f"Circuit {self.name} HALF-OPEN",
                    extra={"correlation_id": correlation_id}
                )
    
    async def _execute_function(self, func: Callable, *args, **kwargs) -> Any:
        """Execute the protected function."""
        if asyncio.iscoroutinefunction(func):
            return await func(*args, **kwargs)
        return func(*args, **kwargs)
    
    async def _execute_fallback(self, fallback: Callable, *args, **kwargs) -> Any:
        """Execute fallback function."""
        if asyncio.iscoroutinefunction(fallback):
            return await fallback(*args, **kwargs)
        return fallback(*args, **kwargs)
    
    async def _record_success(self, correlation_id: str):
        """Record successful execution."""
        self.consecutive_failures = 0
        self.consecutive_successes += 1
        self.stats["successes"] += 1
        
        if self.state == CircuitState.HALF_OPEN:
            if self.consecutive_successes >= self.config.success_threshold:
                self.state = CircuitState.CLOSED
                self.stats["state_changes"] += 1
                logger.info(
                    f"Circuit {self.name} CLOSED",
                    extra={"correlation_id": correlation_id}
                )
    
    async def _record_failure(self, error: Exception, correlation_id: str):
        """Record failed execution."""
        self.consecutive_failures += 1
        self.consecutive_successes = 0
        self.stats["failures"] += 1
        self.last_failure_time = time.time()
        
        logger.warning(
            f"Circuit {self.name} failure: {error}",
            extra={"correlation_id": correlation_id}
        )
        
        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            self.stats["state_changes"] += 1
            logger.error(
                f"Circuit {self.name} reopened",
                extra={"correlation_id": correlation_id}
            )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get circuit breaker statistics."""
        return {
            "name": self.name,
            "state": self.state.value,
            **self.stats
        }

class CircuitBreakerOpenError(Exception):
    """Raised when circuit breaker is open."""
    pass
