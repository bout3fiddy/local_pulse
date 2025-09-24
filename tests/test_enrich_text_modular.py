"""
Test Suite for Modular Text Enrichment System

Purpose:
    Comprehensive test coverage for the new modular text enrichment system.
    Tests the clean interfaces, protocol compliance, and integration between
    all components while maintaining the same functionality as the legacy system.

Test Coverage:
    - TextEnricher facade interface and backward compatibility
    - Modular enrichment orchestrator workflow
    - Entity extraction with OpenRouter integration
    - Multi-provider enrichment (Spotify, Google KG, Places, Tavily)
    - Filtering and formatting services
    - Configuration management and validation
    - Error handling and graceful degradation

Design Decisions:
    - Test the public interfaces, not internal implementation details
    - Mock external API calls to avoid dependency on real services
    - Test protocol compliance and contract adherence
    - Validate data flow through the modular architecture
    - Test backward compatibility with existing usage patterns
"""

import json
import pytest
import os
from unittest.mock import Mock, patch, MagicMock
from typing import Dict, List, Any

from de_onderbuik.core.enrich_text import TextEnricher, enrich_text, TextEnrichmentError
from de_onderbuik.enrichment import (
    create_text_enricher, EnrichmentConfig, EntityData, EnrichmentData
)


# Test fixtures
@pytest.fixture
def mock_api_credentials():
    """Mock API credentials for testing."""
    return {
        "openrouter_api_key": "test_openrouter_key",
        "openrouter_model": "test-model",
        "google_kg_api_key": "test_kg_key",
        "google_places_api_key": "test_places_key",
        "tavily_api_key": "test_tavily_key",
        "spotify_client_id": "test_spotify_id",
        "spotify_client_secret": "test_spotify_secret"
    }


@pytest.fixture
def sample_entities():
    """Sample entity data for testing."""
    return [
        EntityData(
            name="Radiohead",
            entity_type="performer",
            context="extracted from poster",
            confidence=0.9,
            source="text_extraction"
        ),
        EntityData(
            name="Ziggo Dome",
            entity_type="venue",
            context="extracted from poster",
            confidence=0.8,
            source="text_extraction"
        )
    ]


class TestModularTextEnricherInterface:
    """Test the main TextEnricher interface for backward compatibility."""
    
    def test_textenricher_initialization_with_modular_system(self, mock_api_credentials):
        """Test TextEnricher initialization uses modular system."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_orchestrator = Mock()
            mock_orchestrator.get_available_providers.return_value = ['spotify', 'google_kg']
            mock_create.return_value = mock_orchestrator
            
            enricher = TextEnricher(**mock_api_credentials)
            
            # Verify modular system was called
            mock_create.assert_called_once_with(**mock_api_credentials, timeout=30.0)
            assert enricher.orchestrator == mock_orchestrator
            assert enricher.available_providers == ['spotify', 'google_kg']
    
    def test_textenricher_enrich_text_delegates_to_orchestrator(self, mock_api_credentials):
        """Test that enrich_text method delegates to modular orchestrator."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_orchestrator = Mock()
            mock_orchestrator.get_available_providers.return_value = ['spotify']
            mock_orchestrator.enrich_text.return_value = "enriched result"
            mock_create.return_value = mock_orchestrator
            
            enricher = TextEnricher(**mock_api_credentials)
            result = enricher.enrich_text(
                "test text",
                max_entities=5,
                display_progress=True
            )
            
            # Verify delegation with correct configuration
            assert result == "enriched result"
            mock_orchestrator.enrich_text.assert_called_once()
            
            # Check configuration was created correctly
            call_args = mock_orchestrator.enrich_text.call_args
            config = call_args[0][1]  # Second argument is config
            assert config.max_entities == 5
            assert config.enable_progress is True

    def test_textenricher_passes_seed_context(self, mock_api_credentials):
        """Test TextEnricher forwards seed entities and event context to orchestrator."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_orchestrator = Mock()
            mock_orchestrator.get_available_providers.return_value = ['spotify']
            mock_orchestrator.enrich_text.return_value = json.dumps({"status": "ok"})
            mock_create.return_value = mock_orchestrator

            enricher = TextEnricher(**mock_api_credentials)
            seed_entities = [{"name": "Test", "entity_type": "performer", "confidence": 0.8}]
            event_context = {"title": "Test Event"}
            result = enricher.enrich_text(
                "test text",
                max_entities=3,
                display_progress=False,
                seed_entities=seed_entities,
                event_context=event_context
            )

            assert json.loads(result) == {"status": "ok"}
            mock_orchestrator.enrich_text.assert_called_once()
            _, call_config, _, _, call_seed_entities, call_event_context = mock_orchestrator.enrich_text.call_args[0]
            assert call_seed_entities == seed_entities
            assert call_event_context == event_context
            assert call_config.max_entities == 3
    
    def test_textenricher_error_handling(self, mock_api_credentials):
        """Test error handling in TextEnricher facade."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_create.side_effect = Exception("Orchestrator creation failed")
            
            with pytest.raises(TextEnrichmentError) as exc_info:
                TextEnricher(**mock_api_credentials)
            
            assert "Failed to initialize text enricher" in str(exc_info.value)
    
    def test_get_available_providers(self, mock_api_credentials):
        """Test getting available providers from TextEnricher."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_orchestrator = Mock()
            mock_orchestrator.get_available_providers.return_value = ['spotify', 'google_kg', 'tavily_web']
            mock_create.return_value = mock_orchestrator
            
            enricher = TextEnricher(**mock_api_credentials)
            providers = enricher.get_available_providers()
            
            assert providers == ['spotify', 'google_kg', 'tavily_web']
            # Verify it returns a copy (not the original list)
            providers.append('test')
            assert enricher.get_available_providers() == ['spotify', 'google_kg', 'tavily_web']


class TestConvenienceFunctionModular:
    """Test the convenience function with modular system."""
    
    def test_convenience_function_uses_modular_system(self):
        """Test that convenience function uses modular system."""
        with patch('de_onderbuik.enrichment.enrich_text') as mock_modular_enrich:
            mock_modular_enrich.return_value = "modular result"
            
            result = enrich_text("test text", max_entities=3, display_progress=True)
            
            assert result == "modular result"
            mock_modular_enrich.assert_called_once_with("test text", 3, True)


class TestEnrichmentConfigValidation:
    """Test configuration validation and management."""
    
    def test_enrichment_config_validation_success(self):
        """Test successful configuration validation."""
        config = EnrichmentConfig(
            max_entities=5,
            max_places=3,
            max_web_results=2,
            timeout_seconds=30.0
        )
        
        # Should not raise any exceptions
        config.validate()
    
    def test_enrichment_config_validation_failures(self):
        """Test configuration validation failures."""
        # Test negative max_entities
        config = EnrichmentConfig(max_entities=-1)
        with pytest.raises(AssertionError):
            config.validate()
        
        # Test zero max_places
        config = EnrichmentConfig(max_places=0)
        with pytest.raises(AssertionError):
            config.validate()
        
        # Test negative timeout
        config = EnrichmentConfig(timeout_seconds=-5.0)
        with pytest.raises(AssertionError):
            config.validate()


class TestModularEnrichmentWorkflow:
    """Test the complete modular enrichment workflow."""
    
    def test_create_text_enricher_with_all_providers(self, mock_api_credentials):
        """Test creating enricher with all providers available."""
        with patch('de_onderbuik.openrouter.OpenRouterClient') as mock_openrouter, \
             patch('de_onderbuik.spotify_extractor.SpotifyExtractor') as mock_spotify, \
             patch('de_onderbuik.google_kg_extractor.GoogleKGExtractor') as mock_kg, \
             patch('de_onderbuik.google_places_extractor.GooglePlacesExtractor') as mock_places, \
             patch('de_onderbuik.tavily_extractor.TavilyExtractor') as mock_tavily:
            
            # Mock successful initialization
            mock_openrouter.return_value = Mock()
            mock_spotify.return_value = Mock()
            mock_kg.return_value = Mock()
            mock_places.return_value = Mock()
            mock_tavily.return_value = Mock()
            
            orchestrator = create_text_enricher(**mock_api_credentials)
            
            # Verify orchestrator was created
            assert orchestrator is not None
            
            # Verify all providers are available
            providers = orchestrator.get_available_providers()
            expected_providers = ['spotify', 'google_kg', 'google_places', 'tavily_web']
            
            for provider in expected_providers:
                assert provider in providers
    
    def test_create_text_enricher_with_partial_providers(self):
        """Test creating enricher when some providers fail to initialize."""
        with patch('de_onderbuik.openrouter.OpenRouterClient') as mock_openrouter, \
             patch('de_onderbuik.spotify_extractor.SpotifyExtractor') as mock_spotify, \
             patch('de_onderbuik.google_kg_extractor.GoogleKGExtractor') as mock_kg, \
             patch('de_onderbuik.google_places_extractor.GooglePlacesExtractor') as mock_places, \
             patch('de_onderbuik.tavily_extractor.TavilyExtractor') as mock_tavily:
            
            # Mock some successful, some failed initialization
            mock_openrouter.return_value = Mock()
            mock_spotify.return_value = Mock()
            mock_kg.side_effect = Exception("KG failed")
            mock_places.side_effect = Exception("Places failed")
            mock_tavily.return_value = Mock()
            
            orchestrator = create_text_enricher()
            
            # Verify orchestrator was created despite failures
            assert orchestrator is not None
            
            # Verify only successful providers are available
            providers = orchestrator.get_available_providers()
            assert 'spotify' in providers
            assert 'tavily_web' in providers
            assert 'google_kg' not in providers
            assert 'google_places' not in providers


class TestEntityDataModel:
    """Test the EntityData model and its usage."""
    
    def test_entity_data_creation(self):
        """Test EntityData creation with all fields."""
        entity = EntityData(
            name="Test Artist",
            entity_type="performer",
            context="test context",
            confidence=0.95,
            source="test_source",
            metadata={"test": "data"}
        )
        
        assert entity.name == "Test Artist"
        assert entity.entity_type == "performer"
        assert entity.context == "test context"
        assert entity.confidence == 0.95
        assert entity.source == "test_source"
        assert entity.metadata == {"test": "data"}
    
    def test_entity_data_defaults(self):
        """Test EntityData with default values."""
        entity = EntityData(
            name="Test Entity",
            entity_type="entity",
            context="test"
        )
        
        assert entity.confidence == 1.0
        assert entity.source == "text_extraction"
        assert entity.metadata == {}


class TestEnrichmentDataModel:
    """Test the EnrichmentData model and its usage."""
    
    def test_enrichment_data_creation(self):
        """Test EnrichmentData creation with default values."""
        data = EnrichmentData()
        
        assert data.spotify == {}
        assert data.knowledge_graph == {}
        assert data.places == {}
        assert data.web_search == {}
        assert data.website_content == {}
        assert data.location is None
        assert data.processing_time == 0.0
        assert data.total_api_calls == 0
        assert data.total_cost == 0.0
        assert isinstance(data.extraction_timestamp, str)
    
    def test_enrichment_data_with_values(self):
        """Test EnrichmentData with populated values."""
        spotify_data = {"artist": "data"}
        kg_data = {"entity": "info"}
        
        data = EnrichmentData(
            spotify=spotify_data,
            knowledge_graph=kg_data,
            processing_time=5.5,
            total_api_calls=10,
            total_cost=0.05
        )
        
        assert data.spotify == spotify_data
        assert data.knowledge_graph == kg_data
        assert data.processing_time == 5.5
        assert data.total_api_calls == 10
        assert data.total_cost == 0.05


class TestBackwardCompatibility:
    """Test backward compatibility with existing usage patterns."""
    
    def test_import_patterns_work(self):
        """Test that existing import patterns still work."""
        # These imports should work without errors
        from de_onderbuik.core.enrich_text import TextEnricher
        from de_onderbuik.core.enrich_text import enrich_text
        from de_onderbuik.core.enrich_text import TextEnrichmentError
        
        # Verify classes/functions exist
        assert TextEnricher is not None
        assert enrich_text is not None
        assert TextEnrichmentError is not None
    
    def test_textenricher_api_compatibility(self, mock_api_credentials):
        """Test that TextEnricher API matches expected interface."""
        with patch('de_onderbuik.enrichment.create_text_enricher') as mock_create:
            mock_orchestrator = Mock()
            mock_orchestrator.get_available_providers.return_value = ['spotify']
            mock_orchestrator.enrich_text.return_value = "test result"
            mock_create.return_value = mock_orchestrator
            
            # Test initialization with same parameters as legacy system
            enricher = TextEnricher(
                openrouter_api_key="test_key",
                google_kg_api_key="test_kg",
                spotify_client_id="test_spotify_id",
                timeout=45.0
            )
            
            # Test enrich_text method with same signature
            result = enricher.enrich_text(
                raw_text="test text",
                max_entities=8,
                max_places=4,
                max_web_results=2,
                display_progress=True
            )
            
            assert result == "test result"
            
            # Verify get_available_providers method exists
            providers = enricher.get_available_providers()
            assert isinstance(providers, list)


def test_modular_system_integration():
    """Integration test for the complete modular system."""
    sample_entities = [
        EntityData("Test Artist", "performer", "test", confidence=0.9)
    ]
    
    with patch('de_onderbuik.enrichment.entity_extraction.OpenRouterEntityExtractor') as mock_extractor, \
         patch('de_onderbuik.enrichment.providers.SpotifyEnrichmentProvider') as mock_spotify, \
         patch('de_onderbuik.enrichment.filtering.RuleBasedEnrichmentFilter') as mock_filter, \
         patch('de_onderbuik.enrichment.formatting.ComprehensiveEnrichmentFormatter') as mock_formatter:
        
        # Mock entity extractor
        mock_extractor_instance = Mock()
        mock_extractor_instance.extract_entities.return_value = sample_entities
        mock_extractor_instance.extract_location.return_value = None
        mock_extractor_instance.extract_entities_from_website.return_value = []
        mock_extractor_instance.extract_urls.return_value = []
        mock_extractor.return_value = mock_extractor_instance
        
        # Mock Spotify provider
        mock_spotify_instance = Mock()
        mock_spotify_instance.is_available.return_value = True
        mock_spotify_instance.get_provider_name.return_value = "spotify"
        mock_spotify_instance.enrich_entities.return_value = {"Test Artist": {"data": "spotify_data"}}
        mock_spotify.return_value = mock_spotify_instance
        
        # Mock filter
        mock_filter_instance = Mock()
        mock_filter_instance.filter_enrichment_data.return_value = EnrichmentData(
            spotify={"Test Artist": {"data": "filtered_spotify"}}
        )
        mock_filter.return_value = mock_filter_instance
        
        # Mock formatter
        mock_formatter_instance = Mock()
        mock_formatter_instance.format_enrichment.return_value = "formatted output"
        mock_formatter.return_value = mock_formatter_instance
        
        # Test the integration
        config = EnrichmentConfig(max_entities=5)
        
        from de_onderbuik.enrichment.orchestrator import TextEnrichmentOrchestrator
        
        orchestrator = TextEnrichmentOrchestrator(
            entity_extractor=mock_extractor_instance,
            enrichment_providers=[mock_spotify_instance],
            enrichment_filter=mock_filter_instance,
            enrichment_formatter=mock_formatter_instance
        )
        
        result = orchestrator.enrich_text("test text", config)
        
        # Verify the workflow was executed
        assert result == "formatted output"
        mock_extractor_instance.extract_entities.assert_called()
        mock_spotify_instance.enrich_entities.assert_called()
        mock_filter_instance.filter_enrichment_data.assert_called()
        mock_formatter_instance.format_enrichment.assert_called()


class TestErrorHandlingModular:
    """Test error handling in the modular system."""
    
    def test_enrichment_error_when_no_entity_extractor(self):
        """Test error handling when entity extraction fails."""
        with patch('de_onderbuik.enrichment.entity_extraction.OpenRouterEntityExtractor') as mock_extractor:
            mock_extractor_instance = Mock()
            mock_extractor_instance.extract_entities.side_effect = Exception("Extraction failed")
            mock_extractor.return_value = mock_extractor_instance
            
            from de_onderbuik.enrichment.orchestrator import TextEnrichmentOrchestrator
            from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
            from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
            
            orchestrator = TextEnrichmentOrchestrator(
                entity_extractor=mock_extractor_instance,
                enrichment_providers=[],
                enrichment_filter=RuleBasedEnrichmentFilter(),
                enrichment_formatter=ComprehensiveEnrichmentFormatter()
            )
            
            config = EnrichmentConfig()
            
            with pytest.raises(Exception):  # Should propagate the extraction error
                orchestrator.enrich_text("test text", config)
    
    def test_graceful_degradation_with_provider_failures(self):
        """Test that system works even when some providers fail."""
        sample_entities = [EntityData("Test", "performer", "test")]
        
        with patch('de_onderbuik.enrichment.entity_extraction.OpenRouterEntityExtractor') as mock_extractor:
            mock_extractor_instance = Mock()
            mock_extractor_instance.extract_entities.return_value = sample_entities
            mock_extractor_instance.extract_location.return_value = None
            mock_extractor_instance.extract_entities_from_website.return_value = []
            mock_extractor_instance.extract_urls.return_value = []
            mock_extractor.return_value = mock_extractor_instance
            
            # Mock a failing provider
            failing_provider = Mock()
            failing_provider.is_available.return_value = True
            failing_provider.get_provider_name.return_value = "failing_provider"
            failing_provider.enrich_entities.side_effect = Exception("Provider failed")
            
            # Mock a working provider
            working_provider = Mock()
            working_provider.is_available.return_value = True
            working_provider.get_provider_name.return_value = "working_provider"
            working_provider.enrich_entities.return_value = {"Test": {"data": "success"}}
            
            from de_onderbuik.enrichment.orchestrator import TextEnrichmentOrchestrator
            from de_onderbuik.enrichment.filtering import RuleBasedEnrichmentFilter
            from de_onderbuik.enrichment.formatting import ComprehensiveEnrichmentFormatter
            
            orchestrator = TextEnrichmentOrchestrator(
                entity_extractor=mock_extractor_instance,
                enrichment_providers=[failing_provider, working_provider],
                enrichment_filter=RuleBasedEnrichmentFilter(),
                enrichment_formatter=ComprehensiveEnrichmentFormatter()
            )
            
            config = EnrichmentConfig()
            result = orchestrator.enrich_text("test text", config)
            
            # Should complete successfully despite one provider failing
            assert isinstance(result, str)
            assert len(result) > 0


def test_empty_text_handling():
    """Test handling of empty text input."""
    enricher = TextEnricher()
    
    # Empty string should return empty result
    result = enricher.enrich_text("")
    assert result == ""
    
    # Whitespace-only should return empty result
    result = enricher.enrich_text("   \n\t  ")
    assert result == ""
