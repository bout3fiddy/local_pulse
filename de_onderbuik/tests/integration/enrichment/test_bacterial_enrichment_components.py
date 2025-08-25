#!/usr/bin/env python3
"""
Bacterial-style integration tests for individual enrichment components.
These tests verify each enrichment component works in isolation and can be "yoinked".
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path
from typing import Dict, Any, List
import pytest

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.entity_recognition import EntityRecognitionAgent
from de_onderbuik.agent.enrichment.web_search_strategy import TavilySearchStrategy
from de_onderbuik.agent.enrichment.llm_synthesis_strategy import LLMSynthesisStrategy
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus
from de_onderbuik.clients.search.tavily_client import TavilyClient


class TestBacterialEnrichmentComponents:
    """Test individual enrichment components following bacterial principles."""

    @pytest.fixture
    def sample_artists(self) -> List[str]:
        """Sample artist names for testing."""
        return ['THE BUG CLUB', 'BOWL', 'CROWS', 'DAUFØDT', 'FEMME FUGAZI']

    @pytest.fixture
    def sample_venue(self) -> str:
        """Sample venue name for testing."""
        return 'VOGELFREI UTRECHT'

    @pytest.fixture
    def sample_event_data(self) -> Dict[str, Any]:
        """Sample event data for entity recognition."""
        return {
            'extractedData': [
                {
                    'event_name': 'ELEKTRON LONGING RESILIENCE',
                    'venue_name': 'VOGELFREI UTRECHT',
                    'location': 'UTRECHT',
                    'artists': ['THE BUG CLUB', 'BOWL', 'CROWS'],
                    'description': 'Electronic music event'
                }
            ]
        }

    # Bacterial Test 1: Entity Recognition Component (Yoinkable)
    @pytest.mark.asyncio
    async def test_entity_recognition_identifies_artists(self, sample_event_data):
        """Test that entity recognition correctly identifies artist entities."""
        entity_agent = EntityRecognitionAgent()
        
        task = AgentTask(
            task_id="test_entity_recognition",
            capability="identify_enrichable_entities",
            payload={'raw_event_data': sample_event_data}
        )
        
        result = await entity_agent.execute(task)
        
        # Verify entity recognition succeeded
        assert result.status == TaskStatus.SUCCESS, f"Entity recognition failed: {result.error}"
        
        entities = result.result.get('entities', [])
        artist_entities = [e for e in entities if e.get('entity_type') == 'artist']
        
        # Verify we found artist entities
        assert len(artist_entities) > 0, "No artist entities identified"
        
        # Verify artist entities have proper structure
        for artist_entity in artist_entities:
            assert 'entity_name' in artist_entity, "Artist entity missing entity_name"
            assert 'entity_type' in artist_entity, "Artist entity missing entity_type" 
            assert 'confidence' in artist_entity, "Artist entity missing confidence"
            assert artist_entity['entity_type'] == 'artist'
            assert artist_entity['confidence'] > 0

    @pytest.mark.asyncio
    async def test_entity_recognition_identifies_venues(self, sample_event_data):
        """Test that entity recognition correctly identifies venue entities."""
        entity_agent = EntityRecognitionAgent()
        
        task = AgentTask(
            task_id="test_venue_recognition",
            capability="identify_enrichable_entities", 
            payload={'raw_event_data': sample_event_data}
        )
        
        result = await entity_agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        
        entities = result.result.get('entities', [])
        venue_entities = [e for e in entities if e.get('entity_type') == 'venue']
        
        # Verify we found venue entities
        assert len(venue_entities) > 0, "No venue entities identified"
        
        # Verify venue entity structure
        venue_entity = venue_entities[0]
        assert venue_entity['entity_name'] == sample_event_data['extractedData'][0]['venue_name']
        assert venue_entity['entity_type'] == 'venue'

    # Bacterial Test 2: Web Search Strategy Component (Yoinkable)
    @pytest.mark.asyncio
    async def test_web_search_strategy_finds_artist_info(self, sample_artists):
        """Test that web search strategy finds information for artists."""
        if not os.getenv('TAVILY_API_KEY'):
            pytest.skip("TAVILY_API_KEY not set")
            
        search_strategy = TavilySearchStrategy()
        
        # Test searching for one artist
        test_artist = sample_artists[0]  # 'THE BUG CLUB'
        
        result = await search_strategy.execute(test_artist, {
            'entity_type': 'artist',
            'context': {'role': 'performer', 'event_type': 'electronic music'}
        })
        
        # Verify search succeeded
        assert result['success'], f"Web search failed: {result.get('error')}"
        
        search_results = result.get('results', [])
        assert len(search_results) > 0, "No search results returned"
        
        # Verify search result structure
        first_result = search_results[0]
        assert 'title' in first_result, "Search result missing title"
        assert 'content' in first_result, "Search result missing content"
        assert 'url' in first_result, "Search result missing url"
        
        # Verify content is relevant
        content_lower = first_result['content'].lower()
        artist_lower = test_artist.lower()
        assert any(word in content_lower for word in artist_lower.split()), \
            f"Search content doesn't seem relevant to artist '{test_artist}'"

    @pytest.mark.asyncio
    async def test_web_search_strategy_finds_venue_info(self, sample_venue):
        """Test that web search strategy finds information for venues."""
        if not os.getenv('TAVILY_API_KEY'):
            pytest.skip("TAVILY_API_KEY not set")
            
        search_strategy = TavilySearchStrategy()
        
        result = await search_strategy.execute(sample_venue, {
            'entity_type': 'venue',
            'context': {'venue_type': 'music_venue', 'location': 'Utrecht'}
        })
        
        # Verify search succeeded  
        assert result['success'], f"Venue search failed: {result.get('error')}"
        
        search_results = result.get('results', [])
        assert len(search_results) > 0, "No venue search results returned"
        
        # Verify venue-relevant content
        first_result = search_results[0]
        content_lower = first_result['content'].lower()
        venue_words = sample_venue.lower().split()
        
        assert any(word in content_lower for word in venue_words), \
            f"Venue search content doesn't seem relevant to '{sample_venue}'"

    # Bacterial Test 3: LLM Synthesis Component (Yoinkable) 
    @pytest.mark.asyncio
    async def test_llm_synthesis_creates_structured_artist_data(self):
        """Test that LLM synthesis creates structured data from search results."""
        if not os.getenv('OPENROUTER_API_KEY'):
            pytest.skip("OPENROUTER_API_KEY not set")
            
        synthesis_strategy = LLMSynthesisStrategy()
        
        # Mock search results for testing
        mock_search_results = [
            {
                'title': 'The Bug Club - Electronic Music Band',
                'content': 'The Bug Club is an electronic music duo known for their experimental soundscapes and ambient techno. They perform at underground venues across Europe.',
                'url': 'https://example.com/the-bug-club'
            }
        ]
        
        context = {
            'search_results': mock_search_results,
            'entity_type': 'artist'
        }
        
        result = await synthesis_strategy.execute('THE BUG CLUB', context)
        
        # Verify synthesis succeeded
        assert result.get('success'), f"LLM synthesis failed: {result.get('error')}"
        
        synthesized_data = result.get('synthesized_data', {})
        assert synthesized_data, "No synthesized data returned"
        
        # Verify artist data structure
        expected_fields = ['genres', 'biography', 'style', 'popularity']
        for field in expected_fields:
            assert field in synthesized_data, f"Missing synthesized field: {field}"

    # Bacterial Test 4: Component Integration (Yoinkable Pipeline)
    @pytest.mark.asyncio
    async def test_bacterial_enrichment_pipeline_for_single_artist(self, sample_artists):
        """Test bacterial enrichment pipeline for a single artist (yoinkable)."""
        if not all([os.getenv('TAVILY_API_KEY'), os.getenv('OPENROUTER_API_KEY')]):
            pytest.skip("Required API keys not set")
            
        test_artist = sample_artists[0]
        
        # Step 1: Search (bacterial component)
        search_strategy = TavilySearchStrategy()
        search_result = await search_strategy.execute(test_artist, {
            'entity_type': 'artist',
            'context': {'role': 'performer'}
        })
        
        assert search_result['success'], "Search step failed"
        search_results = search_result.get('results', [])
        assert len(search_results) > 0, "No search results"
        
        # Step 2: Synthesis (bacterial component)  
        synthesis_strategy = LLMSynthesisStrategy()
        synthesis_context = {
            'search_results': search_results,
            'entity_type': 'artist'
        }
        
        synthesis_result = await synthesis_strategy.execute(test_artist, synthesis_context)
        
        # Verify end-to-end pipeline worked
        assert synthesis_result.get('success'), "Synthesis step failed"
        
        synthesized_data = synthesis_result.get('synthesized_data', {})
        assert synthesized_data, "No final enriched data"
        
        # Verify we have meaningful enrichment
        enriched_artist = {
            'name': test_artist,
            'original_data': {'entity_name': test_artist, 'entity_type': 'artist'},
            'search_data': search_result,
            'enriched_data': synthesized_data,
            'enrichment_source': 'bacterial_pipeline_test'
        }
        
        # Save enrichment result for inspection
        test_result_path = Path(f"./enriched_events_storage/bacterial_test_{test_artist.replace(' ', '_')}.json")
        test_result_path.parent.mkdir(exist_ok=True)
        
        with open(test_result_path, 'w') as f:
            json.dump(enriched_artist, f, indent=2, default=str)
        
        print(f"✅ Bacterial enrichment pipeline test complete. Result saved to {test_result_path}")
        
        # Assert we have actual enrichment
        assert enriched_artist['enriched_data'].get('genres'), "No genres enriched"
        assert enriched_artist['enriched_data'].get('biography'), "No biography enriched"

    # Bacterial Test 5: Error Handling Components (Yoinkable)
    @pytest.mark.asyncio
    async def test_search_handles_invalid_entity_gracefully(self):
        """Test that search component handles invalid entities gracefully."""
        search_strategy = TavilySearchStrategy()
        
        result = await search_strategy.execute("", {  # Empty entity name
            'entity_type': 'artist',
            'context': {}
        })
        
        # Should handle gracefully, not crash
        assert isinstance(result, dict), "Search should return dict even for invalid input"
        assert 'success' in result, "Search result should have success field"
        
        # May succeed with empty results or fail gracefully
        if not result['success']:
            assert 'error' in result, "Failed search should include error message"

    @pytest.mark.asyncio
    async def test_synthesis_handles_empty_search_results_gracefully(self):
        """Test that synthesis handles empty search results gracefully."""
        if not os.getenv('OPENROUTER_API_KEY'):
            pytest.skip("OPENROUTER_API_KEY not set")
            
        synthesis_strategy = LLMSynthesisStrategy()
        
        # Test with empty search results
        context = {
            'search_results': [],  # Empty results
            'entity_type': 'artist'
        }
        
        result = await synthesis_strategy.execute('UNKNOWN ARTIST', context)
        
        # Should handle gracefully
        assert isinstance(result, dict), "Synthesis should return dict even for empty input"
        assert 'success' in result, "Synthesis result should have success field"


# Bacterial Helper Functions (Yoinkable)
def extract_artist_names_from_event(event_data: Dict) -> List[str]:
    """Extract artist names from raw event data (yoinkable function)."""
    extracted_data = event_data.get('extractedData', [])
    if not extracted_data:
        return []
    
    first_event = extracted_data[0]
    artists = first_event.get('artists', [])
    
    return [artist for artist in artists if isinstance(artist, str) and artist.strip()]


def verify_enrichment_quality(enriched_data: Dict) -> Dict[str, Any]:
    """Verify quality of enrichment data (yoinkable function)."""
    quality_metrics = {
        'has_genres': bool(enriched_data.get('genres')),
        'has_biography': bool(enriched_data.get('biography')),
        'has_style_info': bool(enriched_data.get('style')),
        'genres_count': len(enriched_data.get('genres', [])),
        'biography_length': len(str(enriched_data.get('biography', ''))),
        'overall_quality_score': 0
    }
    
    # Calculate overall quality score
    score = 0
    if quality_metrics['has_genres']:
        score += 30
    if quality_metrics['has_biography']:
        score += 40 
    if quality_metrics['has_style_info']:
        score += 20
    if quality_metrics['genres_count'] >= 2:
        score += 10
    
    quality_metrics['overall_quality_score'] = score
    return quality_metrics


def create_enrichment_comparison(original: Dict, enriched: Dict) -> Dict[str, Any]:
    """Create comparison between original and enriched data (yoinkable function)."""
    return {
        'original_fields': list(original.keys()),
        'enriched_fields': list(enriched.keys()),
        'new_fields_added': list(set(enriched.keys()) - set(original.keys())),
        'fields_enhanced': [
            field for field in original.keys()
            if field in enriched and len(str(enriched[field])) > len(str(original[field]))
        ],
        'enrichment_ratio': len(enriched) / len(original) if original else float('inf')
    }


if __name__ == "__main__":
    # Run bacterial tests
    pytest.main([__file__, "-v", "--tb=short", "-k", "bacterial"])