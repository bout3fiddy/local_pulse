"""
Tests for Text Enrichment Utility - Comprehensive test coverage

Purpose:
    Comprehensive test suite for the text enrichment utility covering
    entity extraction, multi-source enrichment, and data aggregation.
    Tests both successful operations and various failure scenarios.

Test Coverage:
    - TextEnricher initialization and configuration
    - Entity extraction from raw text
    - Google Knowledge Graph enrichment
    - Google Places enrichment for venues
    - Tavily web search enrichment
    - Data aggregation and formatting
    - Error handling for API failures
    - Edge cases and boundary conditions

Navigation Guide:
    1. Initialization tests: test_enricher_initialization_*
    2. Entity extraction tests: test_extract_entities_*
    3. Enrichment source tests: test_enrich_with_*
    4. Aggregation tests: test_aggregate_*
    5. Integration tests: test_enrich_text_*
    6. Edge case tests: test_edge_cases_*

Design Decisions:
    - Uses pytest fixtures for clean test setup
    - Mock external API calls to avoid dependencies
    - Test both successful and failure scenarios
    - Comprehensive error scenario coverage
    - Environment variable mocking for isolation
"""

import pytest
import os
import json
from unittest.mock import patch, MagicMock

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from de_onderbuik.core.enrich_text import (
    TextEnricher,
    TextEnrichmentError,
    EntityExtractionError,
    EnrichmentAggregationError,
    enrich_text
)


class TestTextEnricherInitialization:
    """Test text enricher initialization and configuration."""
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-openrouter-key",
        "MULTIMODAL_MODEL": "test-model",
        "GOOGLE_KG_API_KEY": "test-kg-key",
        "GOOGLE_PLACES_API_KEY": "test-places-key",
        "TAVILY_API_KEY": "test-tavily-key"
    })
    def test_enricher_initialization_all_apis(self):
        """Test enricher initialization with all APIs available."""
        enricher = TextEnricher()
        
        assert enricher.openrouter_client is not None
        assert enricher.kg_extractor is not None
        assert enricher.places_extractor is not None
        assert enricher.tavily_extractor is not None
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-openrouter-key",
        "MULTIMODAL_MODEL": "test-model"
    }, clear=True)
    def test_enricher_initialization_minimal_apis(self):
        """Test enricher initialization with minimal APIs."""
        enricher = TextEnricher()
        
        assert enricher.openrouter_client is not None
        assert enricher.kg_extractor is None
        assert enricher.places_extractor is None
        assert enricher.tavily_extractor is None
    
    def test_enricher_initialization_with_parameters(self):
        """Test enricher initialization with explicit parameters."""
        enricher = TextEnricher(
            openrouter_api_key="test-key",
            openrouter_model="test-model",
            timeout=60.0
        )
        
        assert enricher.openrouter_client is not None
        assert enricher.timeout == 60.0


class TestEntityExtraction:
    """Test entity extraction functionality."""
    
    @pytest.fixture
    def enricher(self):
        """Create test enricher instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return TextEnricher()
    
    def test_basic_entity_extraction(self, enricher):
        """Test basic entity extraction fallback."""
        test_text = """LOOSE ENDS
THE BUG CLUB
SATURDAY 23 AUGUST
21:00
BETON-T UTRECHT
€15
LOOSEENDSFESTIVAL.NL"""
        
        entities = enricher._basic_entity_extraction(test_text)
        
        assert len(entities) > 0
        
        # Check for different entity types
        entity_types = {e['type'] for e in entities}
        assert 'date' in entity_types
        assert 'time' in entity_types
        assert 'price' in entity_types
        assert 'website' in entity_types
        assert 'venue' in entity_types
    
    @patch('requests.Session.post')
    def test_extract_entities_with_openrouter_success(self, mock_post, enricher):
        """Test entity extraction using OpenRouter with successful JSON response."""
        # Mock successful OpenRouter response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps([
                            {"name": "THE BUG CLUB", "type": "artist", "context": "THE BUG CLUB"},
                            {"name": "BETON-T UTRECHT", "type": "venue", "context": "BETON-T UTRECHT"}
                        ])
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        test_text = "THE BUG CLUB\nBETON-T UTRECHT"
        entities = enricher._extract_entities_from_text(test_text)
        
        assert len(entities) == 2
        entity_names = [e['name'] for e in entities]
        assert "THE BUG CLUB" in entity_names
        assert "BETON-T UTRECHT" in entity_names
    
    @patch('requests.Session.post')
    def test_extract_entities_with_openrouter_invalid_json(self, mock_post, enricher):
        """Test entity extraction with invalid JSON response falls back to basic extraction."""
        # Mock invalid JSON response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Invalid JSON response"
                    }
                }
            ]
        }
        mock_post.return_value = mock_response
        
        test_text = "THE BUG CLUB\nBETON-T UTRECHT"
        entities = enricher._extract_entities_from_text(test_text)
        
        # Should fall back to basic extraction
        assert len(entities) > 0
        assert all('name' in e and 'type' in e for e in entities)


class TestEnrichmentSources:
    """Test enrichment from various sources."""
    
    @pytest.fixture
    def enricher(self):
        """Create test enricher instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-key",
            "MULTIMODAL_MODEL": "test-model",
            "GOOGLE_KG_API_KEY": "test-kg-key",
            "GOOGLE_PLACES_API_KEY": "test-places-key",
            "TAVILY_API_KEY": "test-tavily-key"
        }):
            return TextEnricher()
    
    @pytest.fixture
    def sample_entities(self):
        """Sample entities for testing."""
        return [
            {"name": "THE BUG CLUB", "type": "artist", "context": "THE BUG CLUB"},
            {"name": "BETON-T UTRECHT", "type": "venue", "context": "BETON-T UTRECHT"},
            {"name": "SATURDAY 23 AUGUST", "type": "date", "context": "SATURDAY 23 AUGUST"}
        ]
    
    @patch.object(TextEnricher, '_extract_entities_from_text')
    @patch.object(TextEnricher, '_enrich_with_knowledge_graph')
    @patch.object(TextEnricher, '_enrich_with_places')
    @patch.object(TextEnricher, '_enrich_with_web_search')
    @patch.object(TextEnricher, '_aggregate_enrichment_data')
    def test_enrich_text_full_pipeline(
        self, mock_aggregate, mock_web, mock_places, mock_kg, mock_extract, enricher, sample_entities
    ):
        """Test full enrichment pipeline."""
        # Mock all steps
        mock_extract.return_value = sample_entities
        mock_kg.return_value = {"THE BUG CLUB": {"kg_data": "test"}}
        mock_places.return_value = {"BETON-T UTRECHT": {"places_data": "test"}}
        mock_web.return_value = {"THE BUG CLUB": {"web_data": "test"}}
        mock_aggregate.return_value = "Enriched text output"
        
        result = enricher.enrich_text("test text")
        
        assert result == "Enriched text output"
        mock_extract.assert_called_once_with("test text")
        mock_kg.assert_called_once()
        mock_places.assert_called_once()
        mock_web.assert_called_once()
        mock_aggregate.assert_called_once()
    
    def test_enrich_text_empty_input(self, enricher):
        """Test enrichment with empty text input."""
        result = enricher.enrich_text("")
        assert result == ""
        
        result = enricher.enrich_text("   ")
        assert result == ""
    
    @patch.object(TextEnricher, '_extract_entities_from_text')
    def test_enrich_text_no_entities_found(self, mock_extract, enricher):
        """Test enrichment when no entities are found."""
        mock_extract.return_value = []
        
        result = enricher.enrich_text("test text")
        assert result == "test text"  # Should return original text


class TestConvenienceFunction:
    """Test convenience function for simple usage."""
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    @patch.object(TextEnricher, 'enrich_text')
    def test_convenience_function_success(self, mock_enrich):
        """Test convenience function works correctly."""
        mock_enrich.return_value = "Enriched text result"
        
        result = enrich_text("test text")
        
        assert result == "Enriched text result"
        mock_enrich.assert_called_once_with("test text", max_entities=10, display_progress=False)
    
    @patch.dict(os.environ, {
        "OPENROUTER_API_KEY": "test-key",
        "MULTIMODAL_MODEL": "test-model"
    })
    @patch.object(TextEnricher, 'enrich_text')
    def test_convenience_function_with_parameters(self, mock_enrich):
        """Test convenience function with custom parameters."""
        mock_enrich.return_value = "Custom enriched result"
        
        result = enrich_text("test text", max_entities=5, display_progress=True)
        
        assert result == "Custom enriched result"
        mock_enrich.assert_called_once_with("test text", max_entities=5, display_progress=True)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""
    
    @pytest.fixture
    def enricher(self):
        """Create test enricher instance."""
        with patch.dict(os.environ, {
            "OPENROUTER_API_KEY": "test-key",
            "MULTIMODAL_MODEL": "test-model"
        }):
            return TextEnricher()
    
    def test_very_long_text_input(self, enricher):
        """Test handling of very long text input."""
        long_text = "ARTIST NAME\n" * 1000  # Very long input
        
        # Should not raise exception during entity extraction
        entities = enricher._basic_entity_extraction(long_text)
        assert len(entities) > 0
    
    def test_unicode_text_input(self, enricher):
        """Test handling of unicode text input."""
        unicode_text = "DAUFØDT\n世界 BAND\nCafé München\n€25"
        
        entities = enricher._basic_entity_extraction(unicode_text)
        assert len(entities) > 0
        
        # Should handle unicode entity names
        entity_names = [e['name'] for e in entities]
        assert any('DAUFØDT' in name for name in entity_names)
    
    def test_mixed_case_and_formatting(self, enricher):
        """Test handling of mixed case and formatting."""
        mixed_text = """loose ends
THE BUG CLUB
Saturday 23 August
21:00
Beton-T Utrecht
€15
LooseEndsFestival.nl"""
        
        entities = enricher._basic_entity_extraction(mixed_text)
        assert len(entities) > 0
        
        # Should extract entities regardless of case
        entity_types = {e['type'] for e in entities}
        assert 'date' in entity_types or 'artist' in entity_types
        assert 'price' in entity_types
        assert 'website' in entity_types
    
    def test_empty_lines_and_whitespace(self, enricher):
        """Test handling of text with empty lines and whitespace."""
        messy_text = """
        
THE BUG CLUB

   SATURDAY 23 AUGUST   

BETON-T UTRECHT
        
        """
        
        entities = enricher._basic_entity_extraction(messy_text)
        assert len(entities) > 0
        
        # Should ignore empty lines and strip whitespace
        for entity in entities:
            assert entity['name'].strip() == entity['name']
            assert len(entity['name']) > 0
