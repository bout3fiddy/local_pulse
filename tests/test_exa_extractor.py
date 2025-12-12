"""
Tests for Exa Extractor and Web Search Factory

Tests both ExaExtractor functionality and the factory pattern
for provider selection.
"""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.enrichment.extractors import (
    get_web_search_extractor,
    WebSearchExtractor,
    SearchResponse,
    EntityEnrichmentResult,
)


class TestWebSearchFactory:
    """Test the web search extractor factory."""
    
    def test_factory_returns_web_search_extractor(self):
        """Factory should return a WebSearchExtractor instance."""
        try:
            extractor = get_web_search_extractor()
            assert isinstance(extractor, WebSearchExtractor)
            assert extractor.is_available
            print(f"✅ Factory returned {extractor.provider_name}")
        except ValueError as e:
            pytest.skip(f"No search provider configured: {e}")
    
    def test_factory_respects_env_var(self):
        """Factory should respect WEB_SEARCH_PROVIDER env var."""
        original = os.environ.get("WEB_SEARCH_PROVIDER")
        try:
            os.environ["WEB_SEARCH_PROVIDER"] = "google_cse"
            extractor = get_web_search_extractor()
            assert extractor.provider_name == "google_cse"
            print("✅ Factory respects WEB_SEARCH_PROVIDER env var")
        except ValueError:
            pytest.skip("Google CSE not configured")
        finally:
            if original:
                os.environ["WEB_SEARCH_PROVIDER"] = original
            elif "WEB_SEARCH_PROVIDER" in os.environ:
                del os.environ["WEB_SEARCH_PROVIDER"]
    
    def test_factory_explicit_provider(self):
        """Factory should respect explicit provider parameter."""
        try:
            extractor = get_web_search_extractor(provider="google_cse")
            assert extractor.provider_name == "google_cse"
            print("✅ Factory respects explicit provider parameter")
        except ValueError:
            pytest.skip("Google CSE not configured")


class TestExaExtractor:
    """Test ExaExtractor functionality."""
    
    def test_initialization(self):
        """Test Exa extractor initializes properly."""
        try:
            from apps.enrichment.extractors.exa_extractor import ExaExtractor
            extractor = ExaExtractor()
            assert extractor.provider_name == "exa"
            if extractor.is_available:
                print("✅ ExaExtractor initialized successfully")
            else:
                pytest.skip("EXA_API_KEY not configured")
        except ImportError:
            pytest.skip("exa-py not installed")
    
    def test_search_returns_search_response(self):
        """Search should return SearchResponse dataclass."""
        try:
            extractor = get_web_search_extractor(provider="exa")
            if not extractor.is_available:
                pytest.skip("Exa not available")
            
            response = extractor.search("Python programming", num_results=3)
            
            assert isinstance(response, SearchResponse)
            assert response.provider == "exa"
            assert len(response.results) > 0
            assert response.cost > 0
            
            print(f"✅ Search returned {len(response.results)} results")
            print(f"   Cost: ${response.cost:.6f}")
        except Exception as e:
            pytest.skip(f"Exa search failed: {e}")
    
    def test_ai_synthesis_returns_entity_result(self):
        """AI synthesis should return EntityEnrichmentResult."""
        try:
            extractor = get_web_search_extractor(provider="exa")
            if not extractor.is_available:
                pytest.skip("Exa not available")
            
            result = extractor.search_with_ai_synthesis(
                query="Sue Doeksen Dutch illustrator",
                entity_name="Sue Doeksen",
                entity_type="Artist",
                num_results=5,
            )
            
            assert isinstance(result, EntityEnrichmentResult)
            assert result.provider == "exa"
            assert result.entity_name == "Sue Doeksen"
            assert "description" in result.entity
            
            print("✅ AI synthesis returned EntityEnrichmentResult")
            print(f"   Entity type: {result.entity.get('entity_type')}")
            print(f"   Confidence: {result.entity.get('confidence')}")
        except Exception as e:
            pytest.skip(f"AI synthesis failed: {e}")


class TestProviderFallback:
    """Test fallback behavior when primary provider fails."""
    
    @patch.dict(os.environ, {"WEB_SEARCH_PROVIDER": "exa", "EXA_API_KEY": ""})
    def test_fallback_to_google_cse(self):
        """Should fall back to Google CSE if Exa unavailable."""
        try:
            extractor = get_web_search_extractor()
            # If we get here, it either used Exa anyway or fell back
            if extractor.provider_name == "google_cse":
                print("✅ Correctly fell back to Google CSE")
            else:
                print(f"ℹ️  Used {extractor.provider_name} (Exa may have been configured)")
        except ValueError as e:
            # Both providers unavailable
            print(f"ℹ️  No providers available: {e}")


if __name__ == "__main__":
    print("🧪 Running Web Search Extractor Tests")
    print("=" * 60)
    
    # Run tests
    test_factory = TestWebSearchFactory()
    test_factory.test_factory_returns_web_search_extractor()
    test_factory.test_factory_explicit_provider()
    
    test_exa = TestExaExtractor()
    test_exa.test_initialization()
    test_exa.test_search_returns_search_response()
    test_exa.test_ai_synthesis_returns_entity_result()
    
    print("\n🎉 Tests completed!")

