"""
Integration tests for the complete enrichment flow.

Tests the end-to-end enrichment pipeline including Celery task integration.
"""

import pytest
import json
from unittest.mock import patch, MagicMock, AsyncMock

from local_pulse.app.worker.tasks import enrich_event_task
from local_pulse.data.schemas import (
    EventData, VenueInfo, EnrichmentStatus, EnrichmentResult, 
    CachedArtist, CachedVenue
)
from local_pulse.services.enrichment.enrichment_service import (
    EnhancedEnrichmentService, run_enhanced_enrichment_pipeline
)


@pytest.fixture
def sample_firestore_document():
    """Sample Firestore document structure."""
    return {
        "events": [
            {
                "eventName": "Integration Test Event",
                "artists": ["Integration Artist"],
                "venue": {
                    "name": "Integration Venue",
                    "locationDetails": "Amsterdam"
                },
                "extractionConfidence": 0.9
            }
        ],
        "success": True,
        "processing_timestamp": 1234567890
    }


@pytest.mark.integration
@patch('local_pulse.app.infrastructure.gcp.get_firestore_client')
@patch('local_pulse.services.enrichment.enrichment_service.run_enhanced_enrichment_pipeline')
def test_celery_enrichment_task_success(mock_enrichment_pipeline, mock_firestore_client, sample_firestore_document):
    """Test Celery enrichment task with successful enrichment."""
    
    # Mock Firestore operations
    mock_db = MagicMock()
    mock_firestore_client.return_value = mock_db
    
    # Mock document retrieval
    mock_doc = MagicMock()
    mock_doc.exists = True
    mock_doc.to_dict.return_value = sample_firestore_document
    mock_db.collection.return_value.document.return_value.get.return_value = mock_doc
    
    # Mock document update
    mock_doc_ref = MagicMock()
    mock_db.collection.return_value.document.return_value = mock_doc_ref
    
            # Mock enrichment pipeline result
        mock_result = EnrichmentResult(
            event_id="test_doc_id",
            enriched_venue=None,
            enriched_artists=[
                CachedArtist(
                    name="Integration Artist",
                    enrichment_status=EnrichmentStatus.SUCCESS,
                    genres=["electronic"],
                    social_link="https://example.com"
                )
            ],
            success=True
        )
    
    # Mock the async function call
    import asyncio
    future = asyncio.Future()
    future.set_result(mock_result)
    
    with patch('asyncio.get_event_loop') as mock_get_loop:
        mock_loop = MagicMock()
        mock_get_loop.return_value = mock_loop
        mock_loop.run_until_complete.return_value = mock_result
        
        # Execute
        result = enrich_event_task("test_doc_id")
    
    # Assert
    assert result["success"] is True
    assert result["event_id"] == "test_doc_id"
    assert result["enriched_artists_count"] == 1
    
    # Verify Firestore operations
    mock_db.collection.assert_called_with("events")
    mock_doc_ref.update.assert_called_once()


@pytest.mark.integration
@patch('local_pulse.app.infrastructure.gcp.get_firestore_client')
def test_celery_enrichment_task_document_not_found(mock_firestore_client):
    """Test Celery task handles missing document gracefully."""
    
    # Mock Firestore operations
    mock_db = MagicMock()
    mock_firestore_client.return_value = mock_db
    
    # Mock document not found
    mock_doc = MagicMock()
    mock_doc.exists = False
    mock_db.collection.return_value.document.return_value.get.return_value = mock_doc
    
    # Execute
    result = enrich_event_task("nonexistent_doc_id")
    
    # Assert
    assert result["success"] is False
    assert "not found" in result["error"]
    assert result["event_id"] == "nonexistent_doc_id"


@pytest.mark.integration
@pytest.mark.asyncio
async def test_enrichment_pipeline_with_multiple_artists():
    """Test enrichment pipeline with multiple artists."""
    
    event_data = EventData(
        eventName="Multi Artist Event",
        artists=["Artist1", "Artist2", "Artist3"],
        venue=VenueInfo(name="Multi Venue", locationDetails="Multi City")
    )
    
    with patch('local_pulse.services.enhanced_enrichment_service.EnhancedEnrichmentService') as mock_service_class:
        mock_service = AsyncMock()
        mock_service_class.return_value = mock_service
        
        # Mock query generation for all entities
        mock_service.query_generator.generate_all_queries.return_value = {
            "venue": ["venue query"],
            "Artist1": ["artist1 query"],
            "Artist2": ["artist2 query"],
            "Artist3": ["artist3 query"]
        }
        
                    # Mock enrichment results
            mock_venue = CachedVenue(name="Multi Venue", city="Multi City", enrichment_status=EnrichmentStatus.SUCCESS)
            mock_artists = [
                CachedArtist(name="Artist1", enrichment_status=EnrichmentStatus.SUCCESS),
                CachedArtist(name="Artist2", enrichment_status=EnrichmentStatus.NOT_FOUND),
                CachedArtist(name="Artist3", enrichment_status=EnrichmentStatus.SUCCESS)
            ]
        
        mock_service._enrich_venue_with_queries.return_value = mock_venue
        mock_service._enrich_artist_with_queries.side_effect = mock_artists
        
        # Execute
        result = await run_enhanced_enrichment_pipeline(event_data, "multi_test")
        
        # Assert
        assert result.success is True
        assert len(result.enriched_artists) == 3
        assert result.enriched_venue == mock_venue
        
        # Verify query generation was called once for all entities
        mock_service.query_generator.generate_all_queries.assert_called_once()
        
        # Verify enrichment was called for each entity
        mock_service._enrich_venue_with_queries.assert_called_once()
        assert mock_service._enrich_artist_with_queries.call_count == 3



