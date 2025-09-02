"""
Cost management for API usage and budget control.

This module implements strict cost controls and budget management for
API operations to prevent runaway spending.

Key Features:
- Daily and hourly budget limits
- Per-operation cost tracking
- Real-time spend monitoring
- Budget enforcement

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import os
from datetime import datetime, timedelta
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


class CostManager:
    """
    Manage API costs and enforce budget limits.
    
    This service tracks spending across different operations and
    enforces daily and hourly budget limits.
    """
    
    def __init__(
        self,
        daily_budget: float = 10.0,
        hourly_budget: float = 1.0,
        use_redis: bool = False
    ):
        """
        Initialize cost manager.
        
        @param daily_budget: Maximum daily spend in USD
        @type daily_budget: float
        @param hourly_budget: Maximum hourly spend in USD
        @type hourly_budget: float
        @param use_redis: Whether to use Redis for distributed tracking
        @type use_redis: bool
        """
        self.daily_budget = daily_budget
        self.hourly_budget = hourly_budget
        self.use_redis = use_redis
        
        # Cost estimates per operation (in USD)
        self.costs = {
            "tavily_search": 0.001,      # $0.001 per search
            "llm_synthesis": 0.0005,      # LLM synthesis cost estimate
            "llm_extraction": 0.0003,     # GPT-3.5 extraction
            "embedding_update": 0.0001,   # Embedding generation
            "enrichment": 0.002,          # Combined enrichment operation
        }
        
        # In-memory tracking (for development)
        self.daily_spend = defaultdict(float)
        self.hourly_spend = defaultdict(float)
        
        # Redis client for production
        self.redis = None
        if use_redis and HAS_REDIS:
            redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
            self.redis = aioredis.from_url(redis_url)
        
        self.logger = logger.bind(
            service="cost_manager",
            daily_budget=daily_budget,
            hourly_budget=hourly_budget
        )
    
    async def can_proceed(self, operation: str) -> bool:
        """
        Check if operation is within budget.
        
        @param operation: Type of operation to perform
        @type operation: str
        @return: True if within budget
        @rtype: bool
        """
        # Get current spend
        daily_spend = await self.get_spend("daily")
        hourly_spend = await self.get_spend("hourly")
        
        # Get operation cost
        operation_cost = self.costs.get(operation, 0.001)
        
        # Check daily limit
        if daily_spend + operation_cost > self.daily_budget:
            self.logger.warning(
                "Daily budget would be exceeded",
                daily_spend=daily_spend,
                operation_cost=operation_cost,
                daily_budget=self.daily_budget
            )
            return False
        
        # Check hourly limit
        if hourly_spend + operation_cost > self.hourly_budget:
            self.logger.warning(
                "Hourly budget would be exceeded",
                hourly_spend=hourly_spend,
                operation_cost=operation_cost,
                hourly_budget=self.hourly_budget
            )
            return False
        
        return True
    
    async def record_cost(self, operation: str, actual_cost: Optional[float] = None):
        """
        Track spending for an operation.
        
        @param operation: Type of operation performed
        @type operation: str
        @param actual_cost: Actual cost if known (otherwise use estimate)
        @type actual_cost: Optional[float]
        """
        cost = actual_cost or self.costs.get(operation, 0.001)
        
        # Update tracking
        if self.use_redis and self.redis:
            await self._record_cost_redis(operation, cost)
        else:
            await self._record_cost_memory(operation, cost)
        
        # Log spending
        daily_spend = await self.get_spend("daily")
        hourly_spend = await self.get_spend("hourly")
        
        self.logger.info(
            "Cost recorded",
            operation=operation,
            cost=cost,
            daily_total=daily_spend,
            hourly_total=hourly_spend,
            daily_remaining=self.daily_budget - daily_spend,
            hourly_remaining=self.hourly_budget - hourly_spend
        )
        
        # Warn if approaching limits
        if daily_spend > self.daily_budget * 0.8:
            self.logger.warning(
                "Approaching daily budget limit",
                daily_spend=daily_spend,
                daily_budget=self.daily_budget,
                percentage_used=(daily_spend / self.daily_budget) * 100
            )
        
        if hourly_spend > self.hourly_budget * 0.8:
            self.logger.warning(
                "Approaching hourly budget limit",
                hourly_spend=hourly_spend,
                hourly_budget=self.hourly_budget,
                percentage_used=(hourly_spend / self.hourly_budget) * 100
            )
    
    async def get_spend(self, period: str) -> float:
        """
        Get current spend for period.
        
        @param period: 'daily' or 'hourly'
        @type period: str
        @return: Total spend in USD
        @rtype: float
        """
        if self.use_redis and self.redis:
            return await self._get_spend_redis(period)
        else:
            return await self._get_spend_memory(period)
    
    async def _record_cost_memory(self, operation: str, cost: float):
        """
        Record cost in memory (for development).
        
        @param operation: Operation type
        @type operation: str
        @param cost: Cost in USD
        @type cost: float
        """
        now = datetime.now()
        
        # Daily tracking
        daily_key = now.strftime("%Y-%m-%d")
        self.daily_spend[daily_key] += cost
        
        # Hourly tracking
        hourly_key = now.strftime("%Y-%m-%d-%H")
        self.hourly_spend[hourly_key] += cost
        
        # Clean old entries
        self._cleanup_old_entries()
    
    async def _get_spend_memory(self, period: str) -> float:
        """
        Get spend from memory tracking.
        
        @param period: 'daily' or 'hourly'
        @type period: str
        @return: Total spend
        @rtype: float
        """
        now = datetime.now()
        
        if period == "daily":
            key = now.strftime("%Y-%m-%d")
            return self.daily_spend.get(key, 0.0)
        elif period == "hourly":
            key = now.strftime("%Y-%m-%d-%H")
            return self.hourly_spend.get(key, 0.0)
        else:
            return 0.0
    
    def _cleanup_old_entries(self):
        """
        Remove old tracking entries from memory.
        """
        now = datetime.now()
        
        # Keep only last 7 days
        cutoff_daily = (now - timedelta(days=7)).strftime("%Y-%m-%d")
        self.daily_spend = {
            k: v for k, v in self.daily_spend.items()
            if k >= cutoff_daily
        }
        
        # Keep only last 24 hours
        cutoff_hourly = (now - timedelta(hours=24)).strftime("%Y-%m-%d-%H")
        self.hourly_spend = {
            k: v for k, v in self.hourly_spend.items()
            if k >= cutoff_hourly
        }
    
    async def _record_cost_redis(self, operation: str, cost: float):
        """
        Record cost in Redis (for production).
        
        @param operation: Operation type
        @type operation: str
        @param cost: Cost in USD
        @type cost: float
        """
        if not self.redis:
            return
        
        now = datetime.now()
        
        # Store as cents * 100 for precision
        cost_cents = int(cost * 10000)
        
        # Daily tracking
        daily_key = f"costs:daily:{now.strftime('%Y-%m-%d')}"
        await self.redis.hincrby(daily_key, operation, cost_cents)
        await self.redis.expire(daily_key, 86400 * 7)  # 7 day TTL
        
        # Hourly tracking
        hourly_key = f"costs:hourly:{now.strftime('%Y-%m-%d-%H')}"
        await self.redis.hincrby(hourly_key, operation, cost_cents)
        await self.redis.expire(hourly_key, 86400)  # 24 hour TTL
    
    async def _get_spend_redis(self, period: str) -> float:
        """
        Get spend from Redis.
        
        @param period: 'daily' or 'hourly'
        @type period: str
        @return: Total spend
        @rtype: float
        """
        if not self.redis:
            return 0.0
        
        now = datetime.now()
        
        if period == "daily":
            key = f"costs:daily:{now.strftime('%Y-%m-%d')}"
        elif period == "hourly":
            key = f"costs:hourly:{now.strftime('%Y-%m-%d-%H')}"
        else:
            return 0.0
        
        # Get all costs for period
        costs = await self.redis.hgetall(key)
        
        # Sum and convert back from cents
        total_cents = sum(int(v) for v in costs.values())
        return total_cents / 10000.0
    
    async def get_detailed_spend(self, period: str = "daily") -> Dict[str, float]:
        """
        Get detailed spend breakdown by operation.
        
        @param period: 'daily' or 'hourly'
        @type period: str
        @return: Spend by operation type
        @rtype: Dict[str, float]
        """
        if self.use_redis and self.redis:
            now = datetime.now()
            
            if period == "daily":
                key = f"costs:daily:{now.strftime('%Y-%m-%d')}"
            else:
                key = f"costs:hourly:{now.strftime('%Y-%m-%d-%H')}"
            
            costs = await self.redis.hgetall(key)
            
            # Convert from cents and decode
            return {
                k.decode() if isinstance(k, bytes) else k: int(v) / 10000.0
                for k, v in costs.items()
            }
        else:
            # For in-memory, aggregate by operation
            # This is simplified - production would track per operation
            return {
                "total": await self.get_spend(period)
            }
    
    async def reset_period(self, period: str):
        """
        Reset spend tracking for a period (admin function).
        
        @param period: 'daily' or 'hourly'
        @type period: str
        """
        self.logger.warning(
            "Resetting spend tracking",
            period=period
        )
        
        if self.use_redis and self.redis:
            now = datetime.now()
            
            if period == "daily":
                key = f"costs:daily:{now.strftime('%Y-%m-%d')}"
            else:
                key = f"costs:hourly:{now.strftime('%Y-%m-%d-%H')}"
            
            await self.redis.delete(key)
        else:
            now = datetime.now()
            
            if period == "daily":
                key = now.strftime("%Y-%m-%d")
                self.daily_spend[key] = 0.0
            else:
                key = now.strftime("%Y-%m-%d-%H")
                self.hourly_spend[key] = 0.0
