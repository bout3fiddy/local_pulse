# core/state/redis_connection.py

"""
Redis connection management with pooling and circuit breakers.
Separated from state operations for single responsibility.

Purpose: Manage Redis connections with resilience patterns
Critical Components: Connection pooling, health checks, circuit breaker
Navigation: Initialize -> get_client -> health monitoring
Design Decisions: Separate connection from operations for testability
Dependencies: redis.asyncio
Example Usage:
    manager = RedisConnectionManager(config)
    await manager.initialize()
    client = await manager.get_client()
"""

import asyncio
import time
from typing import Optional
from dataclasses import dataclass
import logging
import redis.asyncio as redis
from redis.exceptions import RedisError, ConnectionError, TimeoutError

logger = logging.getLogger(__name__)

@dataclass
class RedisConfig:
    """Redis configuration with connection pooling."""
    url: str = "redis://localhost:6379"
    max_connections: int = 20
    socket_timeout: float = 5.0
    socket_connect_timeout: float = 5.0
    health_check_interval: int = 30
    retry_on_timeout: bool = True
    decode_responses: bool = True

class RedisConnectionManager:
    """
    Manages Redis connections with resilience patterns.
    
    Responsibilities:
    - Connection pooling for performance
    - Health monitoring and circuit breaking
    - Automatic reconnection attempts
    """
    
    def __init__(self, config: RedisConfig):
        self.config = config
        self.pool = None
        self.client = None
        self._connection_healthy = True
        self._last_health_check = 0
        self._circuit_breaker_open = False
        self._circuit_breaker_failures = 0
        self._circuit_breaker_threshold = 5
        self._circuit_breaker_reset_time = 30
        self._circuit_breaker_opened_at = 0
    
    async def initialize(self) -> bool:
        """Initialize Redis connection with circuit breaker protection."""
        
        # Check circuit breaker
        if self._is_circuit_open():
            logger.warning("Circuit breaker is open, skipping Redis initialization")
            return False
        
        try:
            # Create connection pool
            self.pool = redis.ConnectionPool.from_url(
                self.config.url,
                max_connections=self.config.max_connections,
                socket_timeout=self.config.socket_timeout,
                socket_connect_timeout=self.config.socket_connect_timeout,
                health_check_interval=self.config.health_check_interval,
                retry_on_timeout=self.config.retry_on_timeout,
                decode_responses=self.config.decode_responses
            )
            
            # Create Redis client
            self.client = redis.Redis(connection_pool=self.pool)
            
            # Test connection
            await self.client.ping()
            self._connection_healthy = True
            self._reset_circuit_breaker()
            
            logger.info("Redis connection initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Redis: {e}")
            self._record_failure()
            return False
    
    async def get_client(self) -> Optional[redis.Redis]:
        """Get Redis client if healthy, None if circuit is open."""
        
        if self._is_circuit_open():
            return None
            
        if await self._ensure_healthy():
            return self.client
        return None
    
    def _is_circuit_open(self) -> bool:
        """Check if circuit breaker is open."""
        
        if not self._circuit_breaker_open:
            return False
            
        # Check if enough time has passed to try resetting
        elapsed = time.time() - self._circuit_breaker_opened_at
        if elapsed > self._circuit_breaker_reset_time:
            logger.info("Attempting to reset circuit breaker")
            self._circuit_breaker_open = False
            self._circuit_breaker_failures = 0
            return False
            
        return True
    
    def _record_failure(self):
        """Record a failure and potentially open circuit breaker."""
        
        self._circuit_breaker_failures += 1
        self._connection_healthy = False
        
        if self._circuit_breaker_failures >= self._circuit_breaker_threshold:
            self._circuit_breaker_open = True
            self._circuit_breaker_opened_at = time.time()
            logger.error(
                f"Circuit breaker opened after {self._circuit_breaker_failures} failures"
            )
    
    def _reset_circuit_breaker(self):
        """Reset circuit breaker on successful operation."""
        
        self._circuit_breaker_failures = 0
        self._circuit_breaker_open = False
        self._connection_healthy = True
    
    async def _ensure_healthy(self) -> bool:
        """Ensure Redis connection is healthy with periodic checks."""
        
        current_time = time.time()
        
        # Skip if recently checked
        if (self._connection_healthy and 
            current_time - self._last_health_check < self.config.health_check_interval):
            return True
        
        try:
            if not self.client:
                await self.initialize()
            
            await self.client.ping()
            self._connection_healthy = True
            self._last_health_check = current_time
            self._reset_circuit_breaker()
            return True
            
        except Exception as e:
            logger.warning(f"Redis health check failed: {e}")
            self._record_failure()
            return False
    
    async def cleanup(self):
        """Clean up Redis connections."""
        try:
            if self.client:
                await self.client.close()
            if self.pool:
                await self.pool.disconnect()
            logger.info("Redis connections cleaned up")
        except Exception as e:
            logger.error(f"Error during Redis cleanup: {e}")
