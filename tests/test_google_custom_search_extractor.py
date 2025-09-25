"""
Tests for Google Custom Search Extractor

This module tests both basic Google CSE functionality and the new AI synthesis
feature that makes it equivalent to Tavily for entity enrichment.
"""

import json
import pytest
import sys
from pathlib import Path
from unittest.mock import Mock, patch

# Add the project root to the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from de_onderbuik.extractors.google_custom_search_extractor import (
    GoogleCustomSearchExtractor,
    GoogleCustomSearchAPIError,
    GoogleCustomSearchConfigurationError
)


class TestGoogleCustomSearchExtractor:
    """Test suite for Google Custom Search Extractor."""
    
    def test_initialization_with_credentials(self):
        """Test that extractor initializes properly with valid credentials."""
        try:
            extractor = GoogleCustomSearchExtractor()
            assert extractor.api_key is not None
            assert extractor.cse_id is not None
            assert extractor.service is not None
            assert extractor.cost_tracker is not None
            print("✅ Initialization test passed")
        except GoogleCustomSearchConfigurationError:
            pytest.skip("Google CSE credentials not configured - skipping initialization test")
    
    def test_basic_search_functionality(self):
        """Test basic search functionality."""
        try:
            extractor = GoogleCustomSearchExtractor()
            
            # Test with a simple query
            results = extractor.search(
                query="Python programming language",
                num_results=5
            )
            
            # Verify response structure
            assert "query" in results
            assert "items" in results
            assert "search_information" in results
            assert "statistics" in results
            
            # Verify we got results
            assert len(results["items"]) > 0
            assert results["statistics"]["results_returned"] > 0
            
            print(f"✅ Basic search test passed - got {len(results['items'])} results")
            
        except GoogleCustomSearchConfigurationError:
            pytest.skip("Google CSE credentials not configured - skipping search test")
    
    def test_ai_synthesis_functionality(self):
        """Test AI synthesis with Gemini integration."""
        try:
            extractor = GoogleCustomSearchExtractor()
            
            if not extractor.ai_synthesis_available:
                pytest.skip("OpenRouter/Gemini not configured - skipping AI synthesis test")
            
            # Test with an entity from your poster analysis
            results = extractor.search_with_ai_synthesis(
                query="Sue Doeksen Dutch illustrator artist Netherlands",
                entity_name="Sue Doeksen",
                entity_type="Artist",
                num_results=5
            )
            
            # Verify enhanced response structure
            assert "entity" in results
            assert "ai_generated_summary" in results
            assert "search_metadata" in results
            assert "raw_search_results" in results
            
            # Verify entity structure matches your format
            entity = results["entity"]
            assert "name" in entity
            assert "entity_type" in entity
            assert "confidence" in entity
            assert "description" in entity
            assert "social_media" in entity
            assert "enrichment_data" in entity
            
            # Verify AI summary
            ai_summary = results["ai_generated_summary"]
            assert "content" in ai_summary
            assert "type" in ai_summary
            assert ai_summary["type"] == "gemini_synthesis"
            assert "word_count" in ai_summary
            
            print(f"✅ AI synthesis test passed")
            print(f"   Entity: {entity['name']} ({entity['entity_type']})")
            print(f"   Confidence: {entity['confidence']:.2f}")
            print(f"   Description length: {len(entity['description'])} chars")
            print(f"   AI summary: {ai_summary['word_count']} words")
            
        except GoogleCustomSearchConfigurationError:
            pytest.skip("Google CSE credentials not configured")
        except Exception as e:
            pytest.fail(f"AI synthesis test failed: {e}")


def test_format_compatibility_with_existing_analysis():
    """Test that the new format is compatible with existing entity analysis."""
    try:
        extractor = GoogleCustomSearchExtractor()
        
        if not extractor.ai_synthesis_available:
            pytest.skip("OpenRouter/Gemini not configured")
        
        # Test with entities from IMG_8257 analysis
        test_entities = [
            {"name": "Nick Liefhebber", "type": "Artist", "query": "Nick Liefhebber illustrator Utrecht"},
            {"name": "Vogelfrei", "type": "Venue", "query": "Vogelfrei Utrecht venue Nijverheidsweg"}
        ]
        
        for test_entity in test_entities:
            result = extractor.search_with_ai_synthesis(
                query=test_entity["query"],
                entity_name=test_entity["name"],
                entity_type=test_entity["type"],
                num_results=3
            )
            
            # Verify compatibility with existing format
            entity = result["entity"]
            
            # Check required fields from your existing format
            required_fields = ["name", "entity_type", "confidence", "insights", "is_musical", "social_media", "description"]
            missing_fields = [field for field in required_fields if field not in entity]
            
            if missing_fields:
                pytest.fail(f"Missing required fields for {test_entity['name']}: {missing_fields}")
            
            # Check that we have additional enrichment data
            assert "enrichment_data" in entity
            enrichment = entity["enrichment_data"]
            
            # Verify enrichment structure
            expected_enrichment_fields = ["key_facts", "location_info", "temporal_info", "specialization", "notable_associations"]
            for field in expected_enrichment_fields:
                assert field in enrichment
            
            print(f"✅ Format compatibility verified for {test_entity['name']}")
        
    except GoogleCustomSearchConfigurationError:
        pytest.skip("Google CSE credentials not configured")


def test_cost_tracking_integration():
    """Test that cost tracking works correctly."""
    try:
        extractor = GoogleCustomSearchExtractor()
        initial_cost = extractor.cost_tracker.get_session_total_cost()
        
        # Perform a search
        extractor.search(query="test query", num_results=3)
        
        # Check that cost was tracked
        final_cost = extractor.cost_tracker.get_session_total_cost()
        assert final_cost >= initial_cost  # Should be same or higher (free tier might be $0)
        
        print(f"✅ Cost tracking test passed - cost tracked: ${final_cost - initial_cost:.6f}")
        
    except GoogleCustomSearchConfigurationError:
        pytest.skip("Google CSE credentials not configured")


def test_error_handling():
    """Test error handling for various edge cases."""
    try:
        extractor = GoogleCustomSearchExtractor()
        
        # Test empty query
        with pytest.raises(GoogleCustomSearchAPIError):
            extractor.search("")
        
        # Test invalid num_results
        with pytest.raises(GoogleCustomSearchAPIError):
            extractor.search("test", num_results=15)  # Max is 10
        
        with pytest.raises(GoogleCustomSearchAPIError):
            extractor.search("test", num_results=0)  # Min is 1
        
        print("✅ Error handling tests passed")
        
    except GoogleCustomSearchConfigurationError:
        pytest.skip("Google CSE credentials not configured")


if __name__ == "__main__":
    """Run tests directly for development."""
    
    print("🧪 Running Google Custom Search Extractor Tests")
    print("=" * 60)
    
    # Create test instance
    test_instance = TestGoogleCustomSearchExtractor()
    
    try:
        # Run individual tests
        test_instance.test_initialization_with_credentials()
        test_instance.test_basic_search_functionality()
        test_instance.test_ai_synthesis_functionality()
        
        # Run standalone tests
        test_format_compatibility_with_existing_analysis()
        test_cost_tracking_integration()
        test_error_handling()
        
        print("\n🎉 All tests passed!")
        
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        sys.exit(1)
