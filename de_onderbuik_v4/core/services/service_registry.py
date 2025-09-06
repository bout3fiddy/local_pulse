"""
Service Registry - Central Service Management and Monitoring

Purpose:
    Manages all external service providers with health monitoring,
    rate limiting, cost tracking, and fallback coordination.

Critical Components:
    - ServiceRegistry: Central registry and coordinator
    - HealthMonitor: Tracks service availability
    - RateLimiter: Enforces rate limits across services
    - CostTracker: Monitors spending and enforces budgets

Navigation Guide:
    1. Start with get_provider() for service access
    2. See check_health() for monitoring
    3. Check enforce_limits() for throttling
    4. Review track_usage() for cost management

Design Decisions:
    - Singleton pattern for central management
    - Circuit breakers per service
    - Shared rate limit buckets
    - Trade-off: Complexity vs. resilience

Dependencies:
    - Used by: EnrichmentPipeline, all service consumers
    - Depends on: All service providers, CostManager
    - External: None (orchestrates other services)

Example Usage:
    registry = ServiceRegistry.get_instance()
    tavily = await registry.get_provider("tavily")
    if tavily:
        result = await tavily.research_event(title, date, venue)

Performance Notes:
    - Provider access: <5ms
    - Health checks: <20ms
    - Cost tracking: <10ms
    - Memory usage: ~1MB for all services
"""

import asyncio
from typing import Dict, Any, Optional, Callable, List
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from enum import Enum
import json

from .service_config import ServiceConfiguration, ConfigurationFactory
from .providers.tavily_provider import TavilyProvider
from .providers.google_kg_provider import GoogleKGProvider  
from .providers.google_places_provider import GooglePlacesProvider
from .cost_manager import CostManager
from ..resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA MODELS
# ============================================================================

class ServiceHealth(Enum):
    """Service health states."""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    DISABLED = "disabled"

@dataclass
class ServiceStatus:
    """Service status information."""
    name: str
    health: ServiceHealth
    last_check: datetime
    response_time_ms: Optional[float] = None
    error_rate: float = 0.0
    circuit_breaker_state: str = "closed"
    requests_in_last_hour: int = 0
    cost_today: float = 0.0

@dataclass
class RegistryStats:
    """Registry-wide statistics."""
    total_services: int
    healthy_services: int
    total_requests: int
    total_cost_today: float
    cache_hit_rate: float
    average_response_time: float

# ============================================================================
# SERVICE REGISTRY
# ============================================================================

class ServiceRegistry:
    """
    Central service registry and coordinator.
    
    Manages all external service providers with unified
    health monitoring, cost tracking, and fallback coordination.
    """
    
    _instance: Optional['ServiceRegistry'] = None

    def __init__(self, config: ServiceConfiguration):
        """
        Initialize service registry.
        
        @param config: Service configuration
        @type config: ServiceConfiguration
        """
        self.config = config
        self.providers: Dict[str, Any] = {}
        self.health_status: Dict[str, ServiceStatus] = {}
        self.cost_manager = CostManager(config.total_cost_limit_per_day)
        
        # Rate limiting per service
        self._rate_limiters: Dict[str, Dict[str, Any]] = {}
        
        # Usage tracking
        self.usage_stats = {
            "total_requests": 0,
            "successful_requests": 0,
            "failed_requests": 0,
            "fallback_used": 0,
            "cache_hits": 0
        }
        
        self.initialized = False

    @classmethod
    def get_instance(cls, config: Optional[ServiceConfiguration] = None) -> 'ServiceRegistry':
        """
        Get singleton service registry instance.
        
        @param config: Optional configuration (loads from env if not provided)
        @type config: Optional[ServiceConfiguration]
        @return: Service registry instance
        @rtype: ServiceRegistry
        """
        if cls._instance is None:
            if config is None:
                config = ConfigurationFactory.get_config()
            cls._instance = cls(config)
        
        return cls._instance

    @classmethod
    def reset_instance(cls):
        """Reset singleton instance (for testing)."""
        cls._instance = None

    async def initialize(self) -> None:
        """
        Initialize service registry and all providers.
        
        @raises ConnectionError: If critical services fail to initialize
        """
        if self.initialized:
            return

        logger.info("Initializing service registry")

        # Initialize cost manager
        await self.cost_manager.initialize()

        # Register and initialize providers
        await self._register_providers()
        
        # Initial health check
        await self._check_all_services_health()
        
        self.initialized = True
        
        logger.info(
            "Service registry initialized",
            extra={
                "enabled_services": len(self.providers),
                "healthy_services": len([s for s in self.health_status.values() if s.health == ServiceHealth.HEALTHY]),
                "daily_cost_limit": self.config.total_cost_limit_per_day
            }
        )

    async def get_provider(self, service_name: str) -> Optional[Any]:
        """
        Get provider if healthy and within limits.
        
        @param service_name: Name of the service
        @type service_name: str
        @return: Service provider or None
        @rtype: Optional[Any]
        """
        await self.initialize()

        # Check if service exists
        if service_name not in self.providers:
            logger.warning(f"Service not registered: {service_name}")
            return None

        # Check service health
        status = self.health_status.get(service_name)
        if not status or status.health == ServiceHealth.DISABLED:
            logger.debug(f"Service disabled: {service_name}")
            return None

        if status.health == ServiceHealth.UNHEALTHY:
            logger.warning(f"Service unhealthy: {service_name}")
            return None

        # Check rate limits
        if not await self._check_rate_limit(service_name):
            logger.warning(f"Rate limit exceeded for service: {service_name}")
            return None

        # Check cost limits
        if not await self.cost_manager.check_budget(service_name, 0.01):  # Small estimate
            logger.warning(f"Cost limit exceeded for service: {service_name}")
            return None

        return self.providers[service_name]

    async def execute_with_fallback(self, 
                                  primary_service: str,
                                  fallback_services: List[str],
                                  operation: Callable,
                                  *args, **kwargs) -> Any:
        """
        Execute operation with fallback services.
        
        @param primary_service: Primary service name
        @type primary_service: str
        @param fallback_services: List of fallback service names
        @type fallback_services: List[str]
        @param operation: Operation to execute
        @type operation: Callable
        @return: Operation result
        @rtype: Any
        """
        services_to_try = [primary_service] + fallback_services
        last_exception = None

        for service_name in services_to_try:
            try:
                provider = await self.get_provider(service_name)
                if provider:
                    # Execute operation
                    result = await operation(provider, *args, **kwargs)
                    
                    # Track successful usage
                    if service_name != primary_service:
                        self.usage_stats["fallback_used"] += 1
                        logger.info(f"Used fallback service: {service_name}")
                    
                    self.usage_stats["successful_requests"] += 1
                    return result
                    
            except Exception as e:
                logger.warning(f"Service {service_name} failed: {e}")
                last_exception = e
                
                # Update service health
                await self._record_service_failure(service_name)
                continue

        # All services failed
        self.usage_stats["failed_requests"] += 1
        logger.error(f"All services failed for operation. Last error: {last_exception}")
        
        if last_exception:
            raise last_exception
        else:
            raise RuntimeError("All services unavailable")

    async def get_service_status(self) -> Dict[str, ServiceStatus]:
        """
        Get status of all services.
        
        @return: Service status information
        @rtype: Dict[str, ServiceStatus]
        """
        await self.initialize()
        
        # Update health checks
        await self._check_all_services_health()
        
        return dict(self.health_status)

    async def get_registry_stats(self) -> RegistryStats:
        """
        Get comprehensive registry statistics.
        
        @return: Registry statistics
        @rtype: RegistryStats
        """
        await self.initialize()

        healthy_count = len([
            s for s in self.health_status.values() 
            if s.health == ServiceHealth.HEALTHY
        ])

        # Calculate average response time
        response_times = [
            s.response_time_ms for s in self.health_status.values() 
            if s.response_time_ms is not None
        ]
        avg_response_time = sum(response_times) / len(response_times) if response_times else 0.0

        # Calculate cache hit rate
        total_requests = self.usage_stats["successful_requests"] + self.usage_stats["failed_requests"]
        cache_hit_rate = (
            self.usage_stats["cache_hits"] / max(total_requests, 1)
        )

        return RegistryStats(
            total_services=len(self.providers),
            healthy_services=healthy_count,
            total_requests=total_requests,
            total_cost_today=await self.cost_manager.get_total_cost_today(),
            cache_hit_rate=cache_hit_rate,
            average_response_time=avg_response_time
        )

    # ============================================================================
    # PRIVATE METHODS
    # ============================================================================

    async def _register_providers(self) -> None:
        """Register all configured service providers."""
        # Register Tavily provider
        if self.config.tavily.enabled:
            tavily_provider = TavilyProvider(self.config.tavily)
            self.providers["tavily"] = tavily_provider
            self._init_rate_limiter("tavily", self.config.tavily.rate_limit)
            
            self.health_status["tavily"] = ServiceStatus(
                name="tavily",
                health=ServiceHealth.HEALTHY,
                last_check=datetime.now()
            )

        # Register Google KG provider
        if self.config.google_kg.enabled:
            google_kg_provider = GoogleKGProvider(self.config.google_kg)
            self.providers["google_kg"] = google_kg_provider
            self._init_rate_limiter("google_kg", self.config.google_kg.rate_limit)
            
            self.health_status["google_kg"] = ServiceStatus(
                name="google_kg",
                health=ServiceHealth.HEALTHY,
                last_check=datetime.now()
            )

        # Register Google Places provider
        if self.config.google_places.enabled:
            google_places_provider = GooglePlacesProvider(self.config.google_places)
            self.providers["google_places"] = google_places_provider
            self._init_rate_limiter("google_places", self.config.google_places.rate_limit)
            
            self.health_status["google_places"] = ServiceStatus(
                name="google_places",
                health=ServiceHealth.HEALTHY,
                last_check=datetime.now()
            )

        logger.info(f"Registered {len(self.providers)} service providers")

    def _init_rate_limiter(self, service_name: str, rate_limit: int) -> None:
        """Initialize rate limiter for service."""
        self._rate_limiters[service_name] = {
            "rate_limit": rate_limit,
            "requests": [],
            "last_reset": datetime.now()
        }

    async def _check_rate_limit(self, service_name: str) -> bool:
        """Check if service is within rate limits."""
        if service_name not in self._rate_limiters:
            return True

        limiter = self._rate_limiters[service_name]
        now = datetime.now()
        
        # Clean old requests (older than 1 second)
        cutoff = now - timedelta(seconds=1)
        limiter["requests"] = [req_time for req_time in limiter["requests"] if req_time > cutoff]
        
        # Check if under limit
        current_rate = len(limiter["requests"])
        if current_rate >= limiter["rate_limit"]:
            return False

        # Record this request
        limiter["requests"].append(now)
        return True

    async def _check_all_services_health(self) -> None:
        """Check health of all registered services."""
        for service_name, provider in self.providers.items():
            await self._check_service_health(service_name, provider)

    async def _check_service_health(self, service_name: str, provider: Any) -> None:
        """Check health of a specific service."""
        start_time = datetime.now()
        
        try:
            # Simple health check - get usage stats (lightweight operation)
            if hasattr(provider, 'get_usage_stats'):
                stats = provider.get_usage_stats()
                
                # Calculate response time
                response_time = (datetime.now() - start_time).total_seconds() * 1000
                
                # Determine health based on circuit breaker state
                cb_state = stats.get('circuit_breaker_state', 'closed')
                
                if cb_state == 'open':
                    health = ServiceHealth.UNHEALTHY
                elif cb_state == 'half_open':
                    health = ServiceHealth.DEGRADED
                else:
                    health = ServiceHealth.HEALTHY

                # Update status
                if service_name in self.health_status:
                    status = self.health_status[service_name]
                    status.health = health
                    status.last_check = datetime.now()
                    status.response_time_ms = response_time
                    status.circuit_breaker_state = cb_state

        except Exception as e:
            logger.warning(f"Health check failed for {service_name}: {e}")
            if service_name in self.health_status:
                self.health_status[service_name].health = ServiceHealth.UNHEALTHY

    async def _record_service_failure(self, service_name: str) -> None:
        """Record service failure for health tracking."""
        if service_name in self.health_status:
            status = self.health_status[service_name]
            status.error_rate = min(status.error_rate + 0.1, 1.0)
            
            # Mark as degraded if error rate is high
            if status.error_rate > 0.3:
                status.health = ServiceHealth.DEGRADED
            if status.error_rate > 0.7:
                status.health = ServiceHealth.UNHEALTHY

    def get_fallback_chain(self, enrichment_type: str) -> List[str]:
        """
        Get fallback chain for enrichment type.
        
        @param enrichment_type: Type of enrichment
        @type enrichment_type: str
        @return: Ordered list of service names
        @rtype: List[str]
        """
        fallback_chains = {
            'venue_enrichment': [
                'google_places',  # Primary: Most accurate
                'google_kg',      # Fallback: Free but less detailed
                'tavily',         # Last resort: Web search
            ],
            'artist_enrichment': [
                'google_kg',      # Primary: Good for notable artists
                'tavily',         # Fallback: Web search
            ],
            'event_enrichment': [
                'tavily',         # Primary: Recent web data
                'google_kg',      # Fallback: If event is notable
            ]
        }
        
        # All enrichment is now generic entity enrichment
        chain = fallback_chains.get('entity_enrichment', ['google_kg', 'tavily'])
        
        # Filter to only include available services
        available_chain = [
            service for service in chain 
            if service in self.providers and 
            self.health_status.get(service, {}).health != ServiceHealth.DISABLED
        ]
        
        return available_chain

    async def execute_entity_enrichment(self,
                                      entity_name: str,
                                      **kwargs) -> Dict[str, Any]:
        """
        Execute entity enrichment with automatic fallback.
        
        @param entity_name: Entity to enrich (agnostic to type)
        @type entity_name: str
        @param kwargs: Additional parameters (date, venue, location, etc.)
        @return: Enrichment result
        @rtype: Dict[str, Any]
        """
        fallback_chain = self.get_fallback_chain('entity_enrichment')
        
        if not fallback_chain:
            logger.warning("No services available for entity enrichment")
            return {
                "entity_name": entity_name,
                "error": "No services available",
                "source": "none"
            }

        last_exception = None
        
        for service_name in fallback_chain:
            try:
                provider = await self.get_provider(service_name)
                if not provider:
                    continue

                # Execute appropriate enrichment method based on provider capabilities
                # All enrichment is now generic entity enrichment
                if hasattr(provider, 'enrich_venue') and 'google_places' in service_name:
                    # Google Places is specialized for venue entities
                    result = await provider.enrich_venue(entity_name, **kwargs)
                elif hasattr(provider, 'enrich_entity'):
                    # Generic entity enrichment (Google KG)
                    result = await provider.enrich_entity(entity_name, 'entity', **kwargs)
                elif hasattr(provider, 'research_event'):
                    # Tavily web research for any entity
                    result = await provider.research_event(entity_name, **kwargs)
                else:
                    continue

                # Record cost
                if hasattr(result, 'cost_usd'):
                    await self.cost_manager.record_usage(service_name, result.cost_usd)

                # Track success
                if service_name != fallback_chain[0]:
                    self.usage_stats["fallback_used"] += 1

                self.usage_stats["successful_requests"] += 1
                
                logger.info(
                    f"Enrichment successful with {service_name}",
                    extra={
                        "service": service_name,
                        "enrichment_type": enrichment_type,
                        "entity": entity_name,
                        "fallback_used": service_name != fallback_chain[0]
                    }
                )

                return self._normalize_enrichment_result(result, service_name)

            except Exception as e:
                logger.warning(f"Enrichment failed with {service_name}: {e}")
                last_exception = e
                await self._record_service_failure(service_name)
                continue

        # All services failed
        self.usage_stats["failed_requests"] += 1
        logger.error(f"All enrichment services failed for {entity_name}")
        
        return {
            "entity_name": entity_name,
            "error": f"All services failed: {last_exception}",
            "source": "failed",
            "confidence": 0.0
        }

    def _normalize_enrichment_result(self, result: Any, source: str) -> Dict[str, Any]:
        """Normalize enrichment result to common format."""
        if hasattr(result, '__dict__'):
            normalized = result.__dict__.copy()
        else:
            normalized = result

        # Ensure common fields
        normalized.update({
            "source": source,
            "enriched_at": datetime.now().isoformat(),
            "provider_stats": self.providers[source].get_usage_stats() if hasattr(self.providers[source], 'get_usage_stats') else {}
        })

        return normalized

# ============================================================================
# FALLBACK CHAINS CONFIGURATION
# ============================================================================

ENRICHMENT_FALLBACK_CHAINS = {
    'entity_enrichment': [
        'google_kg',      # Primary: Free entity information for any notable entity
        'google_places',  # Secondary: Detailed venue data if entity is a place
        'tavily',         # Fallback: Web search for any entity type
    ]
}

# ============================================================================
# REGISTRY FACTORY
# ============================================================================

class RegistryFactory:
    """Factory for creating and configuring service registry."""
    
    @staticmethod
    async def create_configured_registry() -> ServiceRegistry:
        """
        Create fully configured service registry.
        
        @return: Initialized service registry
        @rtype: ServiceRegistry
        """
        config = ConfigurationFactory.get_config()
        registry = ServiceRegistry(config)
        await registry.initialize()
        return registry

    @staticmethod
    async def create_test_registry(enabled_services: List[str] = None) -> ServiceRegistry:
        """
        Create registry for testing with limited services.
        
        @param enabled_services: List of services to enable
        @type enabled_services: List[str]
        @return: Test registry
        @rtype: ServiceRegistry
        """
        # Create minimal config for testing
        config = ServiceConfiguration()
        
        # Enable only specified services
        if enabled_services:
            if 'tavily' in enabled_services:
                config.tavily.enabled = True
                config.tavily.api_key = "test_key"
            if 'google_kg' in enabled_services:
                config.google_kg.enabled = True
                config.google_kg.api_key = "test_key"
            if 'google_places' in enabled_services:
                config.google_places.enabled = True
                config.google_places.api_key = "test_key"

        registry = ServiceRegistry(config)
        await registry.initialize()
        return registry
