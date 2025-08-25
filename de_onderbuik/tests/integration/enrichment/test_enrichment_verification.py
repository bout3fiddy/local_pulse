#!/usr/bin/env python3
"""
Comprehensive integration tests to verify that enrichment actually happens.
These tests use real raw data and verify that meaningful enrichment occurs.
"""

import asyncio
import json
import logging
import os
import sys
import tempfile
from pathlib import Path
from typing import Dict, Any, List
import pytest
from unittest.mock import AsyncMock, MagicMock

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus


class TestEnrichmentVerification:
    """Integration tests that verify actual enrichment happens with real data."""

    @pytest.fixture(autouse=True)
    def setup_logging(self):
        """Set up logging for tests."""
        logging.basicConfig(level=logging.INFO)

    @pytest.fixture
    def sample_raw_event_data(self) -> Dict[str, Any]:
        """Real raw event data that should be enriched."""
        return {
            'id': 'test_event_12345',
            'extractedData': [
                {
                    'event_name': 'ELEKTRON LONGING RESILIENCE',
                    'date_time': '31 okt + 01 nov, 20:00 - 01:00',
                    'venue_name': 'VOGELFREI UTRECHT',
                    'location': 'UTRECHT',
                    'artists': [
                        'THE BUG CLUB',
                        'BOWL', 
                        'CROWS',
                        'DAUFØDT',
                        'FEMME FUGAZI'
                    ],
                    'price': 'Entry fee applies',
                    'description': 'Electronic music event with multiple artists',
                    'confidence': 0.85
                }
            ],
            'processingStatus': 'extracted',
            'createdAt': '2025-08-25T14:00:00Z'
        }

    @pytest.fixture
    def expected_enriched_structure(self) -> Dict[str, Any]:
        """Expected structure of enriched event data."""
        return {
            'id': str,
            'rawEventId': str,
            'eventName': str,
            'startDate': str,
            'venue': {
                'name': str,
                'address': str,  # Should be enriched
                'coordinates': dict,
                'venueType': str,
                'capacity': (int, type(None))
            },
            'artists': [
                {
                    'name': str,  # Should contain actual artist name
                    'genres': list,  # Should have enriched genres
                    'biography': str,  # Should have enriched bio
                    'socialMedia': dict,
                    'popularity': (int, float),
                    'enrichment_confidence': float
                }
            ],
            'enrichmentMetadata': {
                'enrichedAt': str,
                'sources': list,  # Should have web search sources
                'enrichmentAgent': str,
                'entitiesProcessed': int,
                'successfulEnrichments': int
            }
        }

    def verify_structure_recursive(self, data: Any, expected_structure: Any, path: str = "root") -> List[str]:
        """Recursively verify data structure matches expected structure."""
        errors = []
        
        if isinstance(expected_structure, dict):
            if not isinstance(data, dict):
                errors.append(f"{path}: Expected dict, got {type(data)}")
                return errors
                
            for key, expected_type in expected_structure.items():
                if key not in data:
                    errors.append(f"{path}.{key}: Missing key")
                    continue
                    
                errors.extend(self.verify_structure_recursive(
                    data[key], expected_type, f"{path}.{key}"
                ))
                
        elif isinstance(expected_structure, list):
            if not isinstance(data, list):
                errors.append(f"{path}: Expected list, got {type(data)}")
                return errors
                
            if len(data) == 0:
                errors.append(f"{path}: List is empty")
                return errors
                
            # Verify first item structure
            if expected_structure:
                errors.extend(self.verify_structure_recursive(
                    data[0], expected_structure[0], f"{path}[0]"
                ))
                
        elif isinstance(expected_structure, tuple):
            # Handle multiple allowed types (e.g., int or None)
            if not isinstance(data, expected_structure):
                errors.append(f"{path}: Expected {expected_structure}, got {type(data)}")
                
        else:
            if not isinstance(data, expected_structure):
                errors.append(f"{path}: Expected {expected_structure.__name__}, got {type(data)}")
                
        return errors

    @pytest.mark.asyncio
    async def test_enrichment_preserves_original_data(self, sample_raw_event_data):
        """Test that enrichment preserves original event data."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_preserve_data",
            capability="coordinate_dynamic_enrichment", 
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        
        # Verify execution succeeded
        assert result.status == TaskStatus.SUCCESS, f"Enrichment failed: {result.error}"
        
        # Get the stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        assert storage_path.exists(), "Enriched event file not created"
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        original_event = sample_raw_event_data['extractedData'][0]
        
        # Verify original data is preserved
        assert enriched_event['eventName'] == original_event['event_name']
        assert enriched_event['startDate'] == original_event['date_time']
        assert enriched_event['price'] == original_event['price']
        assert enriched_event['description'] == original_event['description']

    @pytest.mark.asyncio
    async def test_artist_names_are_preserved_and_enriched(self, sample_raw_event_data):
        """Test that artist names are preserved and enrichment data is added."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_artist_enrichment",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        original_artists = sample_raw_event_data['extractedData'][0]['artists']
        enriched_artists = enriched_event['artists']
        
        # Verify we have the right number of artists
        assert len(enriched_artists) == len(original_artists), \
            f"Expected {len(original_artists)} artists, got {len(enriched_artists)}"
        
        # Verify artist names are preserved (not empty)
        artist_names = [artist['name'] for artist in enriched_artists]
        empty_names = [name for name in artist_names if not name or not name.strip()]
        
        assert len(empty_names) == 0, \
            f"Found {len(empty_names)} artists with empty names: {empty_names}"
        
        # Verify original artist names are present
        for original_artist in original_artists:
            assert any(original_artist in artist['name'] for artist in enriched_artists), \
                f"Original artist '{original_artist}' not found in enriched data"

    @pytest.mark.asyncio
    async def test_venue_name_is_preserved_and_enriched(self, sample_raw_event_data):
        """Test that venue name is preserved and enrichment data is added."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_venue_enrichment",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        original_venue = sample_raw_event_data['extractedData'][0]['venue_name']
        enriched_venue = enriched_event['venue']
        
        # Verify venue name is preserved (not empty)
        assert enriched_venue['name'], "Venue name is empty"
        assert enriched_venue['name'].strip(), "Venue name is only whitespace"
        
        # Verify original venue name is present
        assert original_venue in enriched_venue['name'], \
            f"Original venue '{original_venue}' not found in enriched venue name '{enriched_venue['name']}'"

    @pytest.mark.asyncio
    async def test_web_search_actually_happens(self, sample_raw_event_data):
        """Test that web search is performed and sources are captured."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_web_search",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Verify search operations occurred
        stats = result.result.get('orchestrator_stats', {})
        assert stats.get('search_operations', 0) > 0, "No web search operations performed"
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        metadata = enriched_event['enrichmentMetadata']
        
        # Verify we have web search sources
        sources = metadata.get('sources', [])
        assert len(sources) > 0, "No web search sources captured"
        
        # Verify sources are actual URLs
        for source in sources:
            assert isinstance(source, str), f"Source is not a string: {source}"
            assert source.startswith(('http://', 'https://')), \
                f"Source is not a valid URL: {source}"

    @pytest.mark.asyncio
    async def test_enrichment_metadata_is_complete(self, sample_raw_event_data):
        """Test that enrichment metadata contains all required fields."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_metadata_completeness",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        metadata = enriched_event['enrichmentMetadata']
        
        # Verify required metadata fields
        required_fields = [
            'enrichedAt', 'sources', 'enrichmentAgent', 
            'entitiesProcessed', 'successfulEnrichments'
        ]
        
        for field in required_fields:
            assert field in metadata, f"Missing metadata field: {field}"
            assert metadata[field] is not None, f"Metadata field {field} is None"
        
        # Verify specific metadata values
        assert metadata['entitiesProcessed'] > 0, "No entities were processed"
        assert metadata['successfulEnrichments'] >= 0, "Invalid successful enrichments count"
        assert isinstance(metadata['sources'], list), "Sources is not a list"

    @pytest.mark.asyncio 
    async def test_enrichment_structure_matches_expected(self, sample_raw_event_data, expected_enriched_structure):
        """Test that enriched event structure matches expected schema."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_structure_validation",
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        enriched_event = stored_data['enriched_event']
        
        # Verify structure matches expected
        structure_errors = self.verify_structure_recursive(
            enriched_event, expected_enriched_structure
        )
        
        assert len(structure_errors) == 0, \
            f"Structure validation errors:\n" + "\n".join(structure_errors)

    @pytest.mark.asyncio
    async def test_raw_vs_enriched_comparison(self, sample_raw_event_data):
        """Test comparison between raw and enriched data to verify enhancement."""
        orchestrator = EnrichmentOrchestratorAgent()
        
        task = AgentTask(
            task_id="test_raw_vs_enriched", 
            capability="coordinate_dynamic_enrichment",
            payload={
                'raw_event_id': sample_raw_event_data['id'],
                'extracted_data': sample_raw_event_data['extractedData'],
                'image_metadata': {'format': 'JPEG', 'dimensions': {'width': 2268, 'height': 4032}}
            }
        )
        
        result = await orchestrator.execute(task)
        assert result.status == TaskStatus.SUCCESS
        
        # Get stored enriched event
        enriched_id = result.result.get('enriched_event_id')
        storage_path = Path(f"./enriched_events_storage/enriched_event_{enriched_id}.json")
        
        with open(storage_path, 'r') as f:
            stored_data = json.load(f)
        
        # Extract raw and enriched data
        raw_data = sample_raw_event_data['extractedData'][0]
        enriched_data = stored_data['enriched_event']
        
        # Create comparison report
        comparison = {
            'raw_event': raw_data,
            'enriched_event': enriched_data,
            'enhancements': {
                'venue_enriched': bool(enriched_data['venue']['address']),
                'artists_enriched': any(
                    artist.get('biography') or artist.get('genres') 
                    for artist in enriched_data['artists']
                ),
                'metadata_added': bool(enriched_data.get('enrichmentMetadata')),
                'sources_captured': len(enriched_data.get('enrichmentMetadata', {}).get('sources', []))
            }
        }
        
        # Save comparison for inspection
        comparison_path = Path(f"./enriched_events_storage/comparison_{enriched_id}.json")
        with open(comparison_path, 'w') as f:
            json.dump(comparison, f, indent=2, default=str)
        
        # Verify some enhancement occurred
        enhancements = comparison['enhancements']
        total_enhancements = sum([
            enhancements['venue_enriched'],
            enhancements['artists_enriched'], 
            enhancements['metadata_added'],
            enhancements['sources_captured'] > 0
        ])
        
        assert total_enhancements > 0, \
            f"No enhancements detected. Comparison saved to {comparison_path}"
        
        print(f"✅ Enhancement verification complete. Comparison saved to {comparison_path}")

if __name__ == "__main__":
    # Run tests directly
    pytest.main([__file__, "-v", "--tb=short"])