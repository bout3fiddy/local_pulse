"""
Rate limiting for API calls and throttling.

This module implements rate limiting for various API services to ensure
compliance with service limits and prevent errors.

Key Features:
- Per-service rate limits
- Token bucket algorithm
- Distributed rate limiting with Redis
- Automatic backoff on limit

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import os
import time
import asyncio
from datetime import datetime
from typing import Dict, Optional
from collections import defaultdict

import structlog

# Optional Redis import
try:
    import aioredis
    HAS_REDIS = True
except ImportError:
    HAS_REDIS = False
    aioredis = None

logger = structlog.get_logger(__name__)


class RateLimitException(Exception):
    """Exception raised when rate limit is exceeded."""
    
    def __init__(self, message: str, retry_after: Optional[int] = None):
        """
        Initialize rate limit exception.
        
        @param message: Error message
        @type message: str
        @param retry_after: Seconds to wait before retry
        @type retry_after: Optional[int]
        """
        super().__init__(message)
        self.retry_after = retry_after


class RateLimiter:
    """
    Manage rate limits for various API services.
    
    This service enforces rate limits per service using a token bucket
    algorithm with support for both in-memory and distributed tracking.
    """
    
    def __init__(self, use_redis: bool = False):
        """
        Initialize rate limiter.
        
        @param use_redis: Whether to use Redis for distributed limiting
        @type use_redis: bool
        """
        self.use_redis = use_redis
        
        # Service rate limits (requests per period)
        self.limits = {
            "tavily": {
                "per_minute": 60,
                "per_hour": 1000,
                "per_day": 10000
            },
            "openrouter": {
                "per_minute": 100,
                "per_hour": 5000,
                "per_day": 50000
            },
            "google": {
                "per_minute": 60,
                "per_hour": 3600,
                "per_day": 50000
            }
        }
        
        # In-memory tracking
        self.request_counts = defaultdict(lambda: defaultdict(int))
        self.window_starts = defaultdict(lambda: defaultdict(datetime))
        
        # Redis client for production
        self.redis = None
        if use_redis and HAS_REDIS:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis = aioredis.from_url(redis_url)
        
        self.logger = logger.bind(service="rate_limiter")
    
    async def acquire(self, service: str, tokens: int = 1) -> bool:
        """
        Try to acquire rate limit tokens.
        
        @param service: Service name
        @type service: str
        @param tokens: Number of tokens to acquire
        @type tokens: int
        @return: True if tokens acquired
        @rtype: bool
        """
        if service not in self.limits:
            # Unknown service, allow by default
            return True
        
        if self.use_redis and self.redis:
            return await self._acquire_redis(service, tokens)
        else:
            return await self._acquire_memory(service, tokens)
    
    async def _acquire_memory(self, service: str, tokens: int) -> bool:
        """
        Acquire tokens using in-memory tracking.
        
        @param service: Service name
        @type service: str
        @param tokens: Number of tokens
        @type tokens: int
        @return: True if acquired
        @rtype: bool
        """
        now = datetime.now()
        limits = self.limits[service]
        
        # Check each rate limit period
        for period, limit in limits.items():
            window_key = f"{service}:{period}"
            
            # Determine window duration
            if "minute" in period:
                window_seconds = 60
            elif "hour" in period:
                window_seconds = 3600
            elif "day" in period:
                window_seconds = 86400
            else:
                continue
            
            # Check if window has expired
            if window_key in self.window_starts[service]:
                window_start = self.window_starts[service][window_key]
                elapsed = (now - window_start).total_seconds()
                
                if elapsed >= window_seconds:
                    # Reset window
                    self.request_counts[service][window_key] = 0
                    self.window_starts[service][window_key] = now
            else:
                # Initialize window
                self.window_starts[service][window_key] = now
                self.request_counts[service][window_key] = 0
            
            # Check if we can acquire tokens
            current_count = self.request_counts[service][window_key]
            if current_count + tokens > limit:
                self.logger.warning(
                    "Rate limit would be exceeded",
                    service=service,
                    period=period,
                    current=current_count,
                    requested=tokens,
                    limit=limit
                )
                return False
        
        # All checks passed, acquire tokens
        for period in limits.keys():
            window_key = f"{service}:{period}"
            self.request_counts[service][window_key] += tokens
        
        return True
    
    async def _acquire_redis(self, service: str, tokens: int) -> bool:
        """
        Acquire tokens using Redis for distributed limiting.
        
        @param service: Service name
        @type service: str
        @param tokens: Number of tokens
        @type tokens: int
        @return: True if acquired
        @rtype: bool
        """
        if not self.redis:
            return True
        
        now = datetime.now()
        limits = self.limits[service]
        
        # Use Redis transactions for atomic checks
        for period, limit in limits.items():
            # Generate key based on period
            if "minute" in period:
                key = f"rate:{service}:minute:{now.strftime('%Y%m%d%H%M')}"
                ttl = 60
            elif "hour" in period:
                key = f"rate:{service}:hour:{now.strftime('%Y%m%d%H')}"
                ttl = 3600
            elif "day" in period:
                key = f"rate:{service}:day:{now.strftime('%Y%m%d')}"
                ttl = 86400
            else:
                continue
            
            # Check current count
            current = await self.redis.get(key)
            current_count = int(current) if current else 0
            
            if current_count + tokens > limit:
                self.logger.warning(
                    "Rate limit would be exceeded (Redis)",
                    service=service,
                    period=period,
                    current=current_count,
                    requested=tokens,
                    limit=limit
                )
                return False
        
        # All checks passed, increment counters
        for period, limit in limits.items():
            if "minute" in period:
                key = f"rate:{service}:minute:{now.strftime('%Y%m%d%H%M')}"
                ttl = 60
            elif "hour" in period:
                key = f"rate:{service}:hour:{now.strftime('%Y%m%d%H')}"
                ttl = 3600
            elif "day" in period:
                key = f"rate:{service}:day:{now.strftime('%Y%m%d')}"
                ttl = 86400
            else:
                continue
            
            # Increment and set TTL
            await self.redis.incrby(key, tokens)
            await self.redis.expire(key, ttl)
        
        return True
    
    async def record_usage(self, service: str, tokens: int = 1):
        """
        Record successful API usage (after the fact).
        
        @param service: Service name
        @type service: str
        @param tokens: Number of tokens used
        @type tokens: int
        """
        # This is for tracking actual usage vs attempts
        # Could be used for analytics
        self.logger.debug(
            "Usage recorded",
            service=service,
            tokens=tokens
        )
    
    async def wait_if_limited(self, service: str) -> None:
        """
        Wait if rate limited before proceeding.
        
        @param service: Service name
        @type service: str
        """
        while not await self.acquire(service):
            # Calculate wait time based on shortest window
            wait_time = 1  # Default 1 second
            
            if "minute" in self.limits.get(service, {}):
                # Wait until next minute
                now = datetime.now()
                seconds_until_next_minute = 60 - now.second
                wait_time = max(1, seconds_until_next_minute)
            
            self.logger.info(
                f"Rate limited for {service}, waiting {wait_time}s"
            )
            
            await asyncio.sleep(wait_time)
    
    async def get_remaining(self, service: str, period: str = "minute") -> int:
        """
        Get remaining tokens for a period.
        
        @param service: Service name
        @type service: str
        @param period: Time period
        @type period: str
        @return: Remaining tokens
        @rtype: int
        """
        if service not in self.limits:
            return 1000  # Default high value
        
        period_key = f"per_{period}"
        if period_key not in self.limits[service]:
            return 0
        
        limit = self.limits[service][period_key]
        
        if self.use_redis and self.redis:
            now = datetime.now()
            
            if period == "minute":
                key = f"rate:{service}:minute:{now.strftime('%Y%m%d%H%M')}"
            elif period == "hour":
                key = f"rate:{service}:hour:{now.strftime('%Y%m%d%H')}"
            elif period == "day":
                key = f"rate:{service}:day:{now.strftime('%Y%m%d')}"
            else:
                return 0
            
            current = await self.redis.get(key)
            current_count = int(current) if current else 0
            
            return max(0, limit - current_count)
        else:
            window_key = f"{service}:per_{period}"
            current_count = self.request_counts[service].get(window_key, 0)
            
            return max(0, limit - current_count)
    
    async def reset_limits(self, service: Optional[str] = None):
        """
        Reset rate limits (admin function).
        
        @param service: Service to reset, or None for all
        @type service: Optional[str]
        """
        self.logger.warning(
            "Resetting rate limits",
            service=service or "all"
        )
        
        if self.use_redis and self.redis:
            # Clear Redis keys
            pattern = f"rate:{service}:*" if service else "rate:*"
            keys = await self.redis.keys(pattern)
            
            if keys:
                await self.redis.delete(*keys)
        else:
            # Clear in-memory tracking
            if service:
                self.request_counts[service].clear()
                self.window_starts[service].clear()
            else:
                self.request_counts.clear()
                self.window_starts.clear()
    
    async def get_status(self) -> Dict[str, Dict[str, int]]:
        """
        Get current rate limit status for all services.
        
        @return: Status by service and period
        @rtype: Dict[str, Dict[str, int]]
        """
        status = {}
        
        for service in self.limits.keys():
            status[service] = {}
            
            for period in ["minute", "hour", "day"]:
                remaining = await self.get_remaining(service, period)
                limit = self.limits[service].get(f"per_{period}", 0)
                used = limit - remaining
                
                status[service][period] = {
                    "limit": limit,
                    "used": used,
                    "remaining": remaining,
                    "percentage": (used / limit * 100) if limit > 0 else 0
                }
        
        return status
