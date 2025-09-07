"""
Tests for ServiceRegistry - Central Service Management

Tests cover:
    - Provider registration and initialization
    - Health monitoring and status tracking
    - Rate limiting enforcement
    - Cost tracking integration
    - Fallback execution and coordination
    - Service availability checks
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
import asyncio

from de_onderbuik_v4.core.services.service_registry import (
    ServiceRegistry,
    ServiceHealth,
    ServiceStatus,
    RegistryStats,
    RegistryFactory
)
from de_onderbuik_v4.core.services.service_config import (
    ServiceConfiguration,
    TavilyConfig,
    GoogleKGConfig,
    GooglePlacesConfig
)
from de_onderbuik_v4.core.services.cost_manager import CostManager


@pytest.fixture
def mock_config():
    """Create mock service configuration."""
    config = ServiceConfiguration()
    
    # Enable all services for testing
    config.tavily.enabled = True
    config.tavily.api_key = "test_tavily_key"
    config.tavily.rate_limit = 2
    
    config.google_kg.enabled = True
    config.google_kg.api_key = "test_kg_key"
    config.google_kg.rate_limit = 10
    
    config.google_places.enabled = True
    config.google_places.api_key = "test_places_key"
    config.google_places.rate_limit = 5
    
    config.total_cost_limit_per_day = 10.0
    
    return config


@pytest.fixture
def mock_tavily_provider():
    """Create mock Tavily provider."""
    provider = Mock()
    provider.get_usage_stats = Mock(return_value={
        "requests_made": 5,
        "total_cost": 0.04,
        "circuit_breaker_state": "closed"
    })
    provider.research_event = AsyncMock(return_value={
        "event_title": "Test Event",
        "research_summary": "Test research",
        "cost_usd": 0.008,
        "confidence": 0.8
    })
    return provider


@pytest.fixture
def mock_google_kg_provider():
    """Create mock Google KG provider."""
    provider = Mock()
    provider.get_usage_stats = Mock(return_value={
        "requests_made": 10,
        "entities_found": 8,
        "circuit_breaker_state": "closed"
    })
    provider.enrich_entity = AsyncMock(return_value={
        "entity_name": "Test Entity",
        "confidence": 0.7,
        "cost_usd": 0.0
    })
    return provider


@pytest.fixture
def service_registry(mock_config):
    """Create service registry with mocked configuration."""
    registry = ServiceRegistry(mock_config)
    
    # Reset singleton for testing
    ServiceRegistry._instance = registry
    
    return registry


class TestServiceRegistryInitialization:
    """Test service registry initialization."""
    
    @pytest.mark.asyncio
    async def test_initialize_success(self, mock_config):
        """Test successful registry initialization."""
        registry = ServiceRegistry(mock_config)
        
        with patch.object(registry, '_register_providers', new_callable=AsyncMock), \
             patch.object(registry, '_check_all_services_health', new_callable=AsyncMock), \
             patch.object(registry.cost_manager, 'initialize', new_callable=AsyncMock):
            
            await registry.initialize()
            
            assert registry.initialized is True
            registry._register_providers.assert_called_once()
            registry._check_all_services_health.assert_called_once()
    
    async def test_initialize_idempotent(self, service_registry):
        """Test initialization is idempotent."""
        with patch.object(service_registry, '_register_providers', new_callable=AsyncMock) as mock_register:
            await service_registry.initialize()
            await service_registry.initialize()
            
            # Should only call once
            assert mock_register.call_count == 1
    
    async def test_singleton_pattern(self, mock_config):
        """Test singleton pattern works correctly."""
        # Reset singleton
        ServiceRegistry._instance = None
        
        with patch.object(ServiceConfiguration, 'load_from_env', return_value=mock_config):
            registry1 = ServiceRegistry.get_instance()
            registry2 = ServiceRegistry.get_instance()
            
            assert registry1 is registry2


class TestProviderRegistration:
    """Test provider registration and management."""
    
    async def test_register_providers_all_enabled(self, mock_config):
        """Test registration when all services are enabled."""
        registry = ServiceRegistry(mock_config)
        
        with patch('de_onderbuik_v4.core.services.providers.tavily_provider.TavilyProvider') as MockTavily, \
             patch('de_onderbuik_v4.core.services.providers.google_kg_provider.GoogleKGProvider') as MockKG, \
             patch('de_onderbuik_v4.core.services.providers.google_places_provider.GooglePlacesProvider') as MockPlaces:
            
            await registry._register_providers()
            
            # Should register all enabled providers
            assert "tavily" in registry.providers
            assert "google_kg" in registry.providers
            assert "google_places" in registry.providers
            
            # Should create health status for each
            assert "tavily" in registry.health_status
            assert "google_kg" in registry.health_status
            assert "google_places" in registry.health_status
    
    async def test_register_providers_selective_enable(self, mock_config):
        """Test registration with only some services enabled."""
        # Disable some services
        mock_config.google_kg.enabled = False
        mock_config.google_places.enabled = False
        
        registry = ServiceRegistry(mock_config)
        
        with patch('de_onderbuik_v4.core.services.providers.tavily_provider.TavilyProvider'):
            await registry._register_providers()
            
            # Should only register enabled services
            assert "tavily" in registry.providers
            assert "google_kg" not in registry.providers
            assert "google_places" not in registry.providers


class TestProviderAccess:
    """Test provider access and validation."""
    
    async def test_get_provider_success(self, service_registry, mock_tavily_provider):
        """Test successful provider retrieval."""
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now()
        )
        service_registry.initialized = True
        
        with patch.object(service_registry, '_check_rate_limit', return_value=True), \
             patch.object(service_registry.cost_manager, 'check_budget', return_value=True):
            
            provider = await service_registry.get_provider("tavily")
            
            assert provider is mock_tavily_provider
    
    async def test_get_provider_unhealthy_service(self, service_registry, mock_tavily_provider):
        """Test provider access when service is unhealthy."""
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.UNHEALTHY,
            last_check=datetime.now()
        )
        service_registry.initialized = True
        
        provider = await service_registry.get_provider("tavily")
        
        assert provider is None
    
    async def test_get_provider_rate_limited(self, service_registry, mock_tavily_provider):
        """Test provider access when rate limited."""
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now()
        )
        service_registry.initialized = True
        
        with patch.object(service_registry, '_check_rate_limit', return_value=False):
            provider = await service_registry.get_provider("tavily")
            
            assert provider is None
    
    async def test_get_provider_budget_exceeded(self, service_registry, mock_tavily_provider):
        """Test provider access when budget is exceeded."""
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now()
        )
        service_registry.initialized = True
        
        with patch.object(service_registry, '_check_rate_limit', return_value=True), \
             patch.object(service_registry.cost_manager, 'check_budget', return_value=False):
            
            provider = await service_registry.get_provider("tavily")
            
            assert provider is None


class TestFallbackExecution:
    """Test fallback chain execution."""
    
    async def test_execute_with_fallback_success_primary(self, service_registry, 
                                                        mock_tavily_provider, mock_google_kg_provider):
        """Test fallback execution with primary service success."""
        # Setup providers
        service_registry.providers = {
            "tavily": mock_tavily_provider,
            "google_kg": mock_google_kg_provider
        }
        service_registry.initialized = True
        
        # Mock successful primary service
        async def mock_operation(provider, *args, **kwargs):
            return {"result": "success", "provider": "tavily"}
        
        with patch.object(service_registry, 'get_provider', side_effect=[mock_tavily_provider, None]):
            result = await service_registry.execute_with_fallback(
                primary_service="tavily",
                fallback_services=["google_kg"],
                operation=mock_operation
            )
            
            assert result["result"] == "success"
            assert result["provider"] == "tavily"
            assert service_registry.usage_stats["successful_requests"] == 1
            assert service_registry.usage_stats["fallback_used"] == 0
    
    async def test_execute_with_fallback_primary_fails(self, service_registry,
                                                      mock_tavily_provider, mock_google_kg_provider):
        """Test fallback execution when primary service fails."""
        service_registry.providers = {
            "tavily": mock_tavily_provider,
            "google_kg": mock_google_kg_provider
        }
        service_registry.initialized = True
        
        # Mock primary failure, fallback success
        call_count = 0
        async def mock_operation(provider, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Primary service failed")
            return {"result": "fallback_success", "provider": "google_kg"}
        
        with patch.object(service_registry, 'get_provider', side_effect=[mock_tavily_provider, mock_google_kg_provider]), \
             patch.object(service_registry, '_record_service_failure', new_callable=AsyncMock):
            
            result = await service_registry.execute_with_fallback(
                primary_service="tavily",
                fallback_services=["google_kg"],
                operation=mock_operation
            )
            
            assert result["result"] == "fallback_success"
            assert result["provider"] == "google_kg"
            assert service_registry.usage_stats["fallback_used"] == 1
    
    async def test_execute_with_fallback_all_fail(self, service_registry,
                                                 mock_tavily_provider, mock_google_kg_provider):
        """Test fallback execution when all services fail."""
        service_registry.providers = {
            "tavily": mock_tavily_provider,
            "google_kg": mock_google_kg_provider
        }
        service_registry.initialized = True
        
        # Mock all services failing
        async def mock_operation(provider, *args, **kwargs):
            raise Exception("Service failed")
        
        with patch.object(service_registry, 'get_provider', side_effect=[mock_tavily_provider, mock_google_kg_provider]), \
             patch.object(service_registry, '_record_service_failure', new_callable=AsyncMock):
            
            with pytest.raises(Exception, match="Service failed"):
                await service_registry.execute_with_fallback(
                    primary_service="tavily",
                    fallback_services=["google_kg"],
                    operation=mock_operation
                )
            
            assert service_registry.usage_stats["failed_requests"] == 1


class TestRateLimiting:
    """Test rate limiting functionality."""
    
    async def test_check_rate_limit_within_limit(self, service_registry):
        """Test rate limit check when within limits."""
        service_registry._init_rate_limiter("test_service", rate_limit=5)
        
        # Should allow requests within limit
        for i in range(4):
            result = await service_registry._check_rate_limit("test_service")
            assert result is True
    
    async def test_check_rate_limit_exceeded(self, service_registry):
        """Test rate limit check when limit is exceeded."""
        service_registry._init_rate_limiter("test_service", rate_limit=2)
        
        # Fill up the rate limit
        assert await service_registry._check_rate_limit("test_service") is True
        assert await service_registry._check_rate_limit("test_service") is True
        
        # Should be blocked now
        assert await service_registry._check_rate_limit("test_service") is False
    
    async def test_rate_limit_reset_over_time(self, service_registry):
        """Test rate limit resets over time."""
        service_registry._init_rate_limiter("test_service", rate_limit=2)
        
        # Fill up the rate limit
        assert await service_registry._check_rate_limit("test_service") is True
        assert await service_registry._check_rate_limit("test_service") is True
        assert await service_registry._check_rate_limit("test_service") is False
        
        # Simulate time passing (mock the request timestamps)
        limiter = service_registry._rate_limiters["test_service"]
        old_time = datetime.now() - timedelta(seconds=2)
        limiter["requests"] = [old_time, old_time]  # Old requests
        
        # Should allow new requests
        assert await service_registry._check_rate_limit("test_service") is True


class TestHealthMonitoring:
    """Test service health monitoring."""
    
    async def test_check_service_health_healthy(self, service_registry, mock_tavily_provider):
        """Test health check for healthy service."""
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now() - timedelta(minutes=5)
        )
        
        await service_registry._check_service_health("tavily", mock_tavily_provider)
        
        status = service_registry.health_status["tavily"]
        assert status.health == ServiceHealth.HEALTHY
        assert status.response_time_ms is not None
        assert status.response_time_ms >= 0
    
    async def test_check_service_health_circuit_breaker_open(self, service_registry, mock_tavily_provider):
        """Test health check when circuit breaker is open."""
        # Mock circuit breaker open state
        mock_tavily_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "open"
        }
        
        service_registry.providers["tavily"] = mock_tavily_provider
        service_registry.health_status["tavily"] = ServiceStatus(
            name="tavily",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now()
        )
        
        await service_registry._check_service_health("tavily", mock_tavily_provider)
        
        status = service_registry.health_status["tavily"]
        assert status.health == ServiceHealth.UNHEALTHY
        assert status.circuit_breaker_state == "open"
    
    async def test_check_all_services_health(self, service_registry, mock_tavily_provider, mock_google_kg_provider):
        """Test checking health of all services."""
        service_registry.providers = {
            "tavily": mock_tavily_provider,
            "google_kg": mock_google_kg_provider
        }
        service_registry.health_status = {
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now()),
            "google_kg": ServiceStatus(name="google_kg", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        
        await service_registry._check_all_services_health()
        
        # Both services should have been checked
        for status in service_registry.health_status.values():
            assert status.last_check is not None


class TestFallbackChains:
    """Test fallback chain configuration and execution."""
    
    def test_get_fallback_chain_venue(self, service_registry):
        """Test fallback chain for venue enrichment."""
        # Setup available services
        service_registry.providers = {"google_places": Mock(), "google_kg": Mock(), "tavily": Mock()}
        service_registry.health_status = {
            "google_places": ServiceStatus(name="google_places", health=ServiceHealth.HEALTHY, last_check=datetime.now()),
            "google_kg": ServiceStatus(name="google_kg", health=ServiceHealth.HEALTHY, last_check=datetime.now()),
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        
        chain = service_registry.get_fallback_chain("venue_enrichment")
        
        # Should follow the defined order: places -> kg -> tavily
        assert chain == ["google_places", "google_kg", "tavily"]
    
    def test_get_fallback_chain_filtered_unhealthy(self, service_registry):
        """Test fallback chain filters out unhealthy services."""
        service_registry.providers = {"google_places": Mock(), "google_kg": Mock(), "tavily": Mock()}
        service_registry.health_status = {
            "google_places": ServiceStatus(name="google_places", health=ServiceHealth.UNHEALTHY, last_check=datetime.now()),
            "google_kg": ServiceStatus(name="google_kg", health=ServiceHealth.HEALTHY, last_check=datetime.now()),
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        
        chain = service_registry.get_fallback_chain("venue_enrichment")
        
        # Should exclude unhealthy google_places
        assert "google_places" not in chain
        assert "google_kg" in chain
        assert "tavily" in chain
    
    def test_get_fallback_chain_unknown_type(self, service_registry):
        """Test fallback chain for unknown enrichment type."""
        service_registry.providers = {"tavily": Mock()}
        service_registry.health_status = {
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        
        chain = service_registry.get_fallback_chain("unknown_enrichment")
        
        # Should default to tavily
        assert chain == ["tavily"]


class TestEnrichmentExecution:
    """Test enrichment execution with fallback."""
    
    async def test_execute_enrichment_venue_success(self, service_registry, mock_google_kg_provider):
        """Test successful venue enrichment execution."""
        service_registry.providers = {"google_kg": mock_google_kg_provider}
        service_registry.health_status = {
            "google_kg": ServiceStatus(name="google_kg", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        service_registry.initialized = True
        
        with patch.object(service_registry, 'get_provider', return_value=mock_google_kg_provider), \
             patch.object(service_registry.cost_manager, 'record_usage', new_callable=AsyncMock):
            
            result = await service_registry.execute_enrichment_with_fallback(
                enrichment_type="artist_enrichment",
                entity_name="Test Entity"
            )
            
            assert "entity_name" in result
            assert result["entity_name"] == "Test Entity"
            assert service_registry.usage_stats["successful_requests"] == 1
    
    async def test_execute_enrichment_no_services(self, service_registry):
        """Test enrichment execution with no available services."""
        service_registry.providers = {}
        service_registry.health_status = {}
        service_registry.initialized = True
        
        result = await service_registry.execute_enrichment_with_fallback(
            enrichment_type="venue_enrichment",
            entity_name="Test Venue"
        )
        
        assert "error" in result
        assert "No services available" in result["error"]
    
    async def test_execute_enrichment_all_services_fail(self, service_registry, mock_tavily_provider):
        """Test enrichment when all services in chain fail."""
        service_registry.providers = {"tavily": mock_tavily_provider}
        service_registry.health_status = {
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now())
        }
        service_registry.initialized = True
        
        # Mock provider failure
        async def failing_operation(provider, *args, **kwargs):
            raise Exception("Service failed")
        
        with patch.object(service_registry, 'get_provider', return_value=mock_tavily_provider), \
             patch.object(service_registry, '_record_service_failure', new_callable=AsyncMock):
            
            result = await service_registry.execute_enrichment_with_fallback(
                enrichment_type="event_enrichment",
                entity_name="Test Event"
            )
            
            assert "error" in result
            assert "All services failed" in result["error"]
            assert service_registry.usage_stats["failed_requests"] == 1


class TestServiceStatistics:
    """Test service statistics and monitoring."""
    
    async def test_get_service_status(self, service_registry, mock_tavily_provider):
        """Test getting service status information."""
        service_registry.providers = {"tavily": mock_tavily_provider}
        service_registry.health_status = {
            "tavily": ServiceStatus(
                name="tavily",
                health=ServiceHealth.HEALTHY,
                last_check=datetime.now(),
                response_time_ms=150.0,
                requests_in_last_hour=25
            )
        }
        service_registry.initialized = True
        
        with patch.object(service_registry, '_check_all_services_health', new_callable=AsyncMock):
            status = await service_registry.get_service_status()
            
            assert "tavily" in status
            tavily_status = status["tavily"]
            assert tavily_status.name == "tavily"
            assert tavily_status.health == ServiceHealth.HEALTHY
            assert tavily_status.response_time_ms == 150.0
    
    async def test_get_registry_stats(self, service_registry):
        """Test getting comprehensive registry statistics."""
        # Setup mock health status
        service_registry.health_status = {
            "tavily": ServiceStatus(name="tavily", health=ServiceHealth.HEALTHY, last_check=datetime.now(), response_time_ms=200.0),
            "google_kg": ServiceStatus(name="google_kg", health=ServiceHealth.DEGRADED, last_check=datetime.now(), response_time_ms=500.0)
        }
        service_registry.providers = {"tavily": Mock(), "google_kg": Mock()}
        service_registry.usage_stats = {
            "successful_requests": 80,
            "failed_requests": 20,
            "cache_hits": 60
        }
        service_registry.initialized = True
        
        with patch.object(service_registry.cost_manager, 'get_total_cost_today', return_value=2.50):
            stats = await service_registry.get_registry_stats()
            
            assert stats.total_services == 2
            assert stats.healthy_services == 1  # Only tavily is healthy
            assert stats.total_requests == 100
            assert stats.total_cost_today == 2.50
            assert stats.cache_hit_rate == 0.6  # 60/100
            assert stats.average_response_time == 350.0  # (200+500)/2


class TestServiceFailureHandling:
    """Test service failure handling and recovery."""
    
    async def test_record_service_failure(self, service_registry):
        """Test recording service failures."""
        service_registry.health_status["test_service"] = ServiceStatus(
            name="test_service",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now(),
            error_rate=0.0
        )
        
        await service_registry._record_service_failure("test_service")
        
        status = service_registry.health_status["test_service"]
        assert status.error_rate > 0.0
    
    async def test_service_degradation_on_high_errors(self, service_registry):
        """Test service marked as degraded on high error rate."""
        service_registry.health_status["test_service"] = ServiceStatus(
            name="test_service",
            health=ServiceHealth.HEALTHY,
            last_check=datetime.now(),
            error_rate=0.2
        )
        
        # Record multiple failures
        for _ in range(5):
            await service_registry._record_service_failure("test_service")
        
        status = service_registry.health_status["test_service"]
        assert status.health in [ServiceHealth.DEGRADED, ServiceHealth.UNHEALTHY]
        assert status.error_rate > 0.3
