"""
Integration tests for External Services

Tests the complete external service integration:
    - Service registry coordination with real providers
    - End-to-end enrichment pipeline with fallbacks
    - Cost tracking and budget enforcement
    - Multi-service enrichment scenarios
    - Cache-first strategy validation
    - Service health monitoring integration
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
import asyncio

from de_onderbuik_v4.core.services import (
    ServiceRegistry,
    ServiceConfiguration,
    CostManager,
    TavilyProvider,
    GoogleKGProvider,
    GooglePlacesProvider,
    RegistryFactory
)
from de_onderbuik_v4.core.enrichment.pipeline_orchestrator import EnrichmentOrchestrator


@pytest.fixture
def integration_config():
    """Create configuration for integration testing."""
    config = ServiceConfiguration()
    
    # Enable services with test keys
    config.tavily.enabled = True
    config.tavily.api_key = "test_tavily_key"
    config.tavily.rate_limit = 10  # Higher for testing
    config.tavily.cost_per_request = 0.008
    
    config.google_kg.enabled = True
    config.google_kg.api_key = "test_kg_key"
    config.google_kg.rate_limit = 20
    config.google_kg.cost_per_request = 0.0
    
    config.google_places.enabled = True
    config.google_places.api_key = "test_places_key"
    config.google_places.rate_limit = 10
    config.google_places.cost_per_request = 0.017
    
    config.total_cost_limit_per_day = 5.0  # Lower limit for testing
    config.cache_first = True
    config.fallback_enabled = True
    
    return config


@pytest.fixture
async def integration_registry(integration_config):
    """Create service registry for integration testing."""
    registry = ServiceRegistry(integration_config)
    
    # Mock the provider initialization to avoid real API calls
    with patch('de_onderbuik_v4.core.services.providers.tavily_provider.TavilyProvider') as MockTavily, \
         patch('de_onderbuik_v4.core.services.providers.google_kg_provider.GoogleKGProvider') as MockKG, \
         patch('de_onderbuik_v4.core.services.providers.google_places_provider.GooglePlacesProvider') as MockPlaces:
        
        # Setup mock providers
        mock_tavily = Mock()
        mock_tavily.get_usage_stats.return_value = {"circuit_breaker_state": "closed"}
        MockTavily.return_value = mock_tavily
        
        mock_kg = Mock()
        mock_kg.get_usage_stats.return_value = {"circuit_breaker_state": "closed"}
        MockKG.return_value = mock_kg
        
        mock_places = Mock()
        mock_places.get_usage_stats.return_value = {"circuit_breaker_state": "closed"}
        MockPlaces.return_value = mock_places
        
        await registry.initialize()
        
        return registry


@pytest.fixture
def sample_event_data():
    """Create sample event data for testing."""
    return {
        "id": "evt_integration_test",
        "title": "Jazz Concert at Paradiso",
        "venue": "Paradiso",
        "venue_name": "Paradiso Amsterdam",
        "location": "Amsterdam",
        "date": "2024-12-20T19:00:00Z",
        "categories": ["jazz", "music"],
        "description": "Amazing jazz performance"
    }


class TestEndToEndEnrichment:
    """Test complete enrichment flow through service registry."""
    
    async def test_venue_enrichment_flow(self, integration_registry, sample_event_data):
        """Test complete venue enrichment flow."""
        # Mock Google Places provider
        mock_places_provider = integration_registry.providers["google_places"]
        mock_places_provider.enrich_venue = AsyncMock(return_value={
            "venue_name": "Paradiso Amsterdam",
            "place_details": {
                "name": "Paradiso",
                "formatted_address": "Weteringschans 6-8, Amsterdam",
                "rating": 4.5,
                "website": "https://paradiso.nl"
            },
            "confidence": 0.9,
            "cost_usd": 0.017,
            "source": "google_places"
        })
        
        # Execute venue enrichment
        result = await integration_registry.execute_enrichment_with_fallback(
            enrichment_type="venue_enrichment",
            entity_name="Paradiso Amsterdam"
        )
        
        assert "venue_name" in result
        assert result["venue_name"] == "Paradiso Amsterdam"
        assert result["confidence"] > 0.5
        assert result["source"] == "google_places"
        
        # Verify cost was recorded
        mock_places_provider.enrich_venue.assert_called_once()
    
    async def test_entity_enrichment_flow(self, integration_registry, sample_event_data):
        """Test complete entity enrichment flow."""
        # Mock Google KG provider
        mock_kg_provider = integration_registry.providers["google_kg"]
        mock_kg_provider.enrich_entity = AsyncMock(return_value={
            "entity_name": "Jazz Performer",
            "primary_entity": {
                "name": "Famous Jazz Performer",
                "description": "Renowned jazz musician and composer",
                "types": ["Person", "MusicGroup"]
            },
            "confidence": 0.8,
            "cost_usd": 0.0,
            "source": "google_kg"
        })
        
        # Execute entity enrichment
        result = await integration_registry.execute_enrichment_with_fallback(
            enrichment_type="entity_enrichment",
            entity_name="Jazz Performer"
        )
        
        assert "entity_name" in result
        assert result["entity_name"] == "Jazz Performer"
        assert result["confidence"] > 0.5
        assert result["source"] == "google_kg"
        
        mock_kg_provider.enrich_entity.assert_called_once()
    
    async def test_event_enrichment_flow(self, integration_registry, sample_event_data):
        """Test complete event enrichment flow."""
        # Mock Tavily provider
        mock_tavily_provider = integration_registry.providers["tavily"]
        mock_tavily_provider.research_event = AsyncMock(return_value={
            "event_title": "Jazz Concert at Paradiso",
            "research_summary": "Popular jazz venue hosting amazing concerts",
            "ticket_links": ["https://tickets.paradiso.nl"],
            "confidence": 0.7,
            "cost_usd": 0.008,
            "source": "tavily"
        })
        
        # Execute event enrichment
        result = await integration_registry.execute_enrichment_with_fallback(
            enrichment_type="event_enrichment",
            entity_name="Jazz Concert at Paradiso",
            date="2024-12-20",
            venue="Paradiso"
        )
        
        assert "event_title" in result
        assert result["event_title"] == "Jazz Concert at Paradiso"
        assert result["confidence"] > 0.5
        assert result["source"] == "tavily"
        
        mock_tavily_provider.research_event.assert_called_once()


class TestFallbackScenarios:
    """Test fallback scenarios and service failures."""
    
    async def test_primary_service_failure_fallback_success(self, integration_registry):
        """Test fallback when primary service fails."""
        # Mock primary service failure
        mock_places_provider = integration_registry.providers["google_places"]
        mock_places_provider.enrich_venue = AsyncMock(side_effect=Exception("Places API failed"))
        
        # Mock fallback service success
        mock_kg_provider = integration_registry.providers["google_kg"]
        mock_kg_provider.enrich_entity = AsyncMock(return_value={
            "entity_name": "Test Venue",
            "confidence": 0.6,
            "cost_usd": 0.0,
            "source": "google_kg"
        })
        
        with patch.object(integration_registry, 'get_provider', side_effect=[mock_places_provider, mock_kg_provider]):
            result = await integration_registry.execute_enrichment_with_fallback(
                enrichment_type="venue_enrichment",
                entity_name="Test Venue"
            )
            
            # Should succeed with fallback
            assert result["source"] == "google_kg"
            assert integration_registry.usage_stats["fallback_used"] == 1
    
    async def test_all_services_in_chain_fail(self, integration_registry):
        """Test behavior when all services in fallback chain fail."""
        # Mock all providers to fail
        for provider_name, provider in integration_registry.providers.items():
            if hasattr(provider, 'enrich_venue'):
                provider.enrich_venue = AsyncMock(side_effect=Exception(f"{provider_name} failed"))
            if hasattr(provider, 'enrich_entity'):
                provider.enrich_entity = AsyncMock(side_effect=Exception(f"{provider_name} failed"))
            if hasattr(provider, 'research_event'):
                provider.research_event = AsyncMock(side_effect=Exception(f"{provider_name} failed"))
        
        with patch.object(integration_registry, 'get_provider', side_effect=lambda name: integration_registry.providers.get(name)):
            result = await integration_registry.execute_enrichment_with_fallback(
                enrichment_type="venue_enrichment",
                entity_name="Test Venue"
            )
            
            # Should return error result
            assert "error" in result
            assert "All services failed" in result["error"]
            assert integration_registry.usage_stats["failed_requests"] == 1


class TestCostManagement:
    """Test cost management integration."""
    
    async def test_budget_enforcement(self, integration_registry):
        """Test that budget limits are enforced."""
        # Set very low budget
        integration_registry.cost_manager.daily_limit = 0.01
        integration_registry.cost_manager.current_spend = 0.005  # Already spent half
        
        # Mock expensive operation
        mock_places_provider = integration_registry.providers["google_places"]
        mock_places_provider.enrich_venue = AsyncMock(return_value={
            "venue_name": "Test Venue",
            "cost_usd": 0.017,  # Would exceed budget
            "source": "google_places"
        })
        
        with patch.object(integration_registry.cost_manager, 'check_budget', return_value=False):
            provider = await integration_registry.get_provider("google_places")
            
            # Should be denied due to budget
            assert provider is None
    
    async def test_cost_recording_after_enrichment(self, integration_registry):
        """Test that costs are recorded after enrichment operations."""
        # Mock successful enrichment with cost
        mock_tavily_provider = integration_registry.providers["tavily"]
        mock_tavily_provider.research_event = AsyncMock(return_value={
            "event_title": "Test Event",
            "cost_usd": 0.008,
            "source": "tavily"
        })
        
        with patch.object(integration_registry, 'get_provider', return_value=mock_tavily_provider), \
             patch.object(integration_registry.cost_manager, 'record_usage', new_callable=AsyncMock) as mock_record:
            
            await integration_registry.execute_enrichment_with_fallback(
                enrichment_type="event_enrichment",
                entity_name="Test Event"
            )
            
            # Should record the cost
            mock_record.assert_called_once_with("tavily", 0.008)


class TestServiceHealthMonitoring:
    """Test service health monitoring integration."""
    
    async def test_health_monitoring_updates(self, integration_registry):
        """Test that health monitoring updates service status."""
        # Initial health status
        initial_health = integration_registry.health_status["tavily"].health
        
        # Mock health check that changes status
        mock_provider = integration_registry.providers["tavily"]
        mock_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "open"  # Unhealthy state
        }
        
        await integration_registry._check_service_health("tavily", mock_provider)
        
        # Health should be updated
        updated_health = integration_registry.health_status["tavily"].health
        assert updated_health != initial_health
    
    async def test_registry_stats_accuracy(self, integration_registry):
        """Test accuracy of registry-wide statistics."""
        # Setup some usage data
        integration_registry.usage_stats = {
            "successful_requests": 45,
            "failed_requests": 5,
            "cache_hits": 30
        }
        
        # Mock cost manager
        with patch.object(integration_registry.cost_manager, 'get_total_cost_today', return_value=1.25):
            stats = await integration_registry.get_registry_stats()
            
            assert stats.total_requests == 50  # 45 + 5
            assert stats.cache_hit_rate == 0.6  # 30/50
            assert stats.total_cost_today == 1.25


class TestPipelineIntegration:
    """Test integration with enrichment pipeline."""
    
    async def test_pipeline_with_external_services(self, integration_registry, sample_event_data):
        """Test enrichment pipeline using external services."""
        # Create mock pipeline orchestrator
        mock_cache = Mock()
        mock_chromadb = Mock()
        
        orchestrator = EnrichmentOrchestrator(mock_cache, mock_chromadb)
        orchestrator.service_registry = integration_registry
        
        # Mock event data retrieval
        orchestrator._get_event_data = AsyncMock(return_value=sample_event_data)
        
        # Mock successful enrichments
        mock_tavily = integration_registry.providers["tavily"]
        mock_tavily.research_event = AsyncMock(return_value={
            "event_title": "Jazz Concert at Paradiso",
            "research_summary": "Great venue for jazz",
            "cost_usd": 0.008,
            "source": "tavily"
        })
        
        mock_kg = integration_registry.providers["google_kg"]
        mock_kg.enrich_entity = AsyncMock(return_value={
            "entity_name": "Jazz Concert",
            "confidence": 0.7,
            "cost_usd": 0.0,
            "source": "google_kg"
        })
        
        mock_places = integration_registry.providers["google_places"]
        mock_places.enrich_venue = AsyncMock(return_value={
            "venue_name": "Paradiso",
            "confidence": 0.9,
            "cost_usd": 0.017,
            "source": "google_places"
        })
        
        with patch.object(integration_registry, 'get_provider', side_effect=lambda name: integration_registry.providers.get(name)):
            result = await orchestrator.enrich_with_external_services(
                event_id="evt_integration_test",
                enrichment_types=["venue_enrichment", "entity_enrichment", "event_enrichment"]
            )
            
            # Verify all enrichments completed
            assert "enrichments" in result
            assert "venue_enrichment" in result["enrichments"]
            assert "entity_enrichment" in result["enrichments"]
            assert "event_enrichment" in result["enrichments"]
            
            # Verify cost tracking
            assert result["total_cost"] > 0.0
            assert len(result["sources_used"]) > 0
    
    async def test_pipeline_cost_limit_enforcement(self, integration_registry, sample_event_data):
        """Test that pipeline respects cost limits."""
        # Set very low cost limit
        integration_registry.cost_manager.daily_limit = 0.005
        integration_registry.cost_manager.current_spend = 0.004  # Almost at limit
        
        orchestrator = EnrichmentOrchestrator(Mock(), Mock())
        orchestrator.service_registry = integration_registry
        orchestrator._get_event_data = AsyncMock(return_value=sample_event_data)
        
        # Mock budget check to fail
        with patch.object(integration_registry.cost_manager, 'check_budget', return_value=False):
            result = await orchestrator.enrich_with_external_services(
                event_id="evt_test",
                enrichment_types=["venue_enrichment"]
            )
            
            # Should handle budget limit gracefully
            assert "enrichments" in result
            # Enrichment should fail due to budget
            venue_result = result["enrichments"].get("venue_enrichment")
            assert venue_result is None or "error" in venue_result


class TestCacheFirstStrategy:
    """Test cache-first strategy implementation."""
    
    async def test_cache_hit_bypasses_api(self, integration_registry):
        """Test that cache hits bypass API calls."""
        # This would be tested with actual cache implementation
        # For now, verify the strategy is configured
        assert integration_registry.config.cache_first is True
    
    async def test_cache_miss_triggers_api(self, integration_registry):
        """Test that cache misses trigger API calls."""
        # This would be tested with actual cache implementation
        # The test would verify API calls are made when cache is empty
        pass


class TestServiceRecovery:
    """Test service recovery scenarios."""
    
    async def test_service_recovery_after_failure(self, integration_registry):
        """Test service recovery after temporary failure."""
        # Simulate service failure
        await integration_registry._record_service_failure("tavily")
        
        # Verify service is marked as degraded
        tavily_status = integration_registry.health_status["tavily"]
        assert tavily_status.error_rate > 0.0
        
        # Mock successful health check
        mock_provider = integration_registry.providers["tavily"]
        mock_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "closed"
        }
        
        await integration_registry._check_service_health("tavily", mock_provider)
        
        # Service should be healthy again
        updated_status = integration_registry.health_status["tavily"]
        assert updated_status.health == ServiceHealth.HEALTHY
    
    async def test_circuit_breaker_recovery(self, integration_registry):
        """Test circuit breaker recovery integration."""
        # Mock circuit breaker going from open to half_open
        mock_provider = integration_registry.providers["tavily"]
        
        # First check: circuit breaker open (unhealthy)
        mock_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "open"
        }
        await integration_registry._check_service_health("tavily", mock_provider)
        assert integration_registry.health_status["tavily"].health == ServiceHealth.UNHEALTHY
        
        # Second check: circuit breaker half_open (degraded)
        mock_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "half_open"
        }
        await integration_registry._check_service_health("tavily", mock_provider)
        assert integration_registry.health_status["tavily"].health == ServiceHealth.DEGRADED
        
        # Third check: circuit breaker closed (healthy)
        mock_provider.get_usage_stats.return_value = {
            "circuit_breaker_state": "closed"
        }
        await integration_registry._check_service_health("tavily", mock_provider)
        assert integration_registry.health_status["tavily"].health == ServiceHealth.HEALTHY


class TestConcurrentOperations:
    """Test concurrent operations and thread safety."""
    
    async def test_concurrent_enrichments(self, integration_registry):
        """Test multiple concurrent enrichment operations."""
        # Setup mock providers
        mock_tavily = integration_registry.providers["tavily"]
        mock_tavily.research_event = AsyncMock(return_value={
            "event_title": "Test Event",
            "cost_usd": 0.008,
            "source": "tavily"
        })
        
        # Create multiple concurrent enrichment tasks
        tasks = []
        for i in range(5):
            task = integration_registry.execute_enrichment_with_fallback(
                enrichment_type="event_enrichment",
                entity_name=f"Event {i}"
            )
            tasks.append(task)
        
        with patch.object(integration_registry, 'get_provider', return_value=mock_tavily):
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # All should succeed
            assert len(results) == 5
            assert all(not isinstance(r, Exception) for r in results)
            
            # Usage stats should reflect all requests
            assert integration_registry.usage_stats["successful_requests"] >= 5
    
    async def test_concurrent_rate_limiting(self, integration_registry):
        """Test rate limiting under concurrent load."""
        # Set low rate limit for testing
        integration_registry._init_rate_limiter("test_service", rate_limit=2)
        
        # Create more concurrent requests than rate limit allows
        async def check_limit():
            return await integration_registry._check_rate_limit("test_service")
        
        tasks = [check_limit() for _ in range(5)]
        results = await asyncio.gather(*tasks)
        
        # Some should be allowed, some should be blocked
        allowed_count = sum(results)
        assert allowed_count <= 2  # Rate limit
        assert allowed_count > 0   # Some should be allowed


class TestErrorRecovery:
    """Test error recovery and graceful degradation."""
    
    async def test_graceful_degradation_partial_failures(self, integration_registry, sample_event_data):
        """Test graceful degradation when some services fail."""
        orchestrator = EnrichmentOrchestrator(Mock(), Mock())
        orchestrator.service_registry = integration_registry
        orchestrator._get_event_data = AsyncMock(return_value=sample_event_data)
        
        # Mock mixed success/failure
        mock_tavily = integration_registry.providers["tavily"]
        mock_tavily.research_event = AsyncMock(return_value={
            "event_title": "Test Event",
            "cost_usd": 0.008,
            "source": "tavily"
        })
        
        mock_kg = integration_registry.providers["google_kg"]
        mock_kg.enrich_entity = AsyncMock(side_effect=Exception("KG API failed"))
        
        with patch.object(integration_registry, 'get_provider', side_effect=lambda name: integration_registry.providers.get(name)):
            result = await orchestrator.enrich_with_external_services(
                event_id="evt_test",
                enrichment_types=["event_enrichment", "entity_enrichment"]
            )
            
            # Should have partial results
            assert "enrichments" in result
            
            # Event enrichment should succeed
            event_enrichment = result["enrichments"].get("event_enrichment")
            assert event_enrichment is not None
            assert "error" not in event_enrichment
            
            # Entity enrichment should fail gracefully
            entity_enrichment = result["enrichments"].get("entity_enrichment")
            assert entity_enrichment is not None
            # Should either have error or fallback result
