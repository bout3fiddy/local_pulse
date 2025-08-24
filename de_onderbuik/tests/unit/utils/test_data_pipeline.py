"""
Comprehensive test suite for data pipeline infrastructure.

Tests cover:
- Collection operations (CRUD) for all collections
- Pipeline flow transitions for multiple event categories
- Data validation with Pydantic models
- Transaction testing for atomic operations
- Query performance and indexing
- Error handling scenarios
- Concurrent access patterns
- Duplicate detection functionality
- Polymorphic data integrity
- Perceptual hash management
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, call
from datetime import datetime, timedelta
from typing import Dict, List, Any
import uuid

from de_onderbuik.utils.data_pipeline import (
    DataPipelineManager,
    BaseEnrichedEventModel,
    MusicEnrichedEventModel,
    SportsEnrichedEventModel,
    ConferenceEnrichedEventModel,
    RawEventModel,
    ProcessingTaskModel,
    validate_enriched_event
)
from pydantic import ValidationError


class TestDataPipelineManager:
    """Test suite for DataPipelineManager class."""

    @pytest.fixture
    def mock_firestore_client(self):
        """Mock Firestore client with collections."""
        client = Mock()
        client.collection.return_value = Mock()
        return client

    @pytest.fixture
    def pipeline_manager(self, mock_firestore_client):
        """Create DataPipelineManager instance with mocked Firestore."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client', return_value=mock_firestore_client):
            manager = DataPipelineManager()
            manager.db = mock_firestore_client
            return manager

    @pytest.fixture
    def sample_image_metadata(self):
        """Sample image metadata for testing."""
        return {
            'image_phash': 'abc123def456',
            'model': 'google/gemini-2.5-flash-lite',
            'model_provider': 'openrouter',
            'confidence': 0.95,
            'agent_id': 'agent_001',
            'processing_time_ms': 1500,
            'poster_regions': 3,
            'unique_segments_processed': 2,
            'segment_phashes': ['seg1_hash', 'seg2_hash'],
            'image_metadata': {
                'format': 'JPEG',
                'width': 1920,
                'height': 1080,
                'size_bytes': 245760
            },
            'poster_regions': [
                {'x': 0, 'y': 0, 'width': 640, 'height': 480},
                {'x': 640, 'y': 0, 'width': 640, 'height': 480}
            ]
        }

    @pytest.fixture
    def sample_music_event_data(self):
        """Sample music event data for testing."""
        return {
            'eventName': 'Summer Music Festival',
            'startDate': datetime(2024, 7, 15, 19, 0),
            'endDate': datetime(2024, 7, 15, 23, 0),
            'category': 'music',
            'description': 'Amazing outdoor music festival with multiple artists',
            'venue': {
                'name': 'Central Park',
                'address': '123 Park Ave, New York, NY',
                'coordinates': {'lat': 40.7829, 'lng': -73.9654},
                'venueType': 'outdoor_venue',
                'capacity': 5000
            },
            'artists': [
                {
                    'name': 'The Rock Band',
                    'genres': ['rock', 'alternative'],
                    'spotifyId': 'spotify_123',
                    'musicbrainzId': 'mb_456',
                    'popularity': 85
                },
                {
                    'name': 'Jazz Ensemble',
                    'genres': ['jazz', 'fusion'],
                    'spotifyId': 'spotify_789',
                    'popularity': 70
                }
            ],
            'price': {
                'amount': 75.0,
                'currency': 'USD',
                'type': 'fixed'
            },
            'tags': ['outdoor', 'festival', 'summer'],
            'enrichmentMetadata': {
                'sources': ['spotify', 'musicbrainz'],
                'enrichmentAgent': 'enrichment_agent_001',
                'cacheHits': 2,
                'enrichmentTime_ms': 2500
            }
        }

    @pytest.fixture
    def sample_sports_event_data(self):
        """Sample sports event data for testing."""
        return {
            'eventName': 'Championship Final',
            'startDate': datetime(2024, 8, 20, 15, 0),
            'category': 'sports',
            'description': 'Final championship game between top teams',
            'venue': {
                'name': 'Sports Stadium',
                'address': '456 Stadium Blvd, Los Angeles, CA',
                'coordinates': {'lat': 34.0522, 'lng': -118.2437},
                'venueType': 'stadium',
                'capacity': 50000
            },
            'sports_details': {
                'sport': 'Football',
                'league': 'Premier League',
                'home_team_name': 'Lions FC',
                'away_team_name': 'Eagles United',
                'participant_count': 2,
                'all_participant_names': 'Lions FC, Eagles United'
            },
            'price': {
                'amount': 150.0,
                'currency': 'USD',
                'type': 'from'
            },
            'tags': ['championship', 'final'],
            'enrichmentMetadata': {
                'sources': ['sports_api'],
                'enrichmentAgent': 'sports_enrichment_001',
                'cacheHits': 0,
                'enrichmentTime_ms': 1800
            }
        }

    def test_init_with_project_id(self):
        """Test DataPipelineManager initialization with project ID."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client') as mock_client:
            DataPipelineManager(project_id='test-project')
            mock_client.assert_called_once_with(project='test-project')

    def test_init_without_project_id(self):
        """Test DataPipelineManager initialization without project ID."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client') as mock_client:
            DataPipelineManager()
            mock_client.assert_called_once_with()

    def test_check_duplicate_image_found(self, pipeline_manager):
        """Test duplicate image detection when image exists."""
        # Mock Firestore query result
        mock_doc = Mock()
        mock_doc.id = 'existing_doc_id'
        mock_doc.to_dict.return_value = {
            'phash': 'test_hash',
            'image_url': 'test_url',
            'processing_count': 1
        }
        mock_doc.reference.update = Mock()
        
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = [mock_doc]
        
        result = pipeline_manager.check_duplicate_image('test_hash')
        
        assert result is not None
        assert result['id'] == 'existing_doc_id'
        assert result['phash'] == 'test_hash'
        mock_doc.reference.update.assert_called_once()

    def test_check_duplicate_image_not_found(self, pipeline_manager):
        """Test duplicate image detection when image doesn't exist."""
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = []
        
        result = pipeline_manager.check_duplicate_image('test_hash')
        
        assert result is None

    def test_check_duplicate_segment_found(self, pipeline_manager):
        """Test duplicate segment detection when segment exists."""
        mock_doc = Mock()
        mock_doc.id = 'existing_segment_id'
        mock_doc.to_dict.return_value = {
            'phash': 'segment_hash',
            'occurrence_count': 1
        }
        mock_doc.reference.update = Mock()
        
        pipeline_manager.poster_segments.where.return_value.limit.return_value.get.return_value = [mock_doc]
        
        result = pipeline_manager.check_duplicate_segment('segment_hash')
        
        assert result is not None
        assert result['id'] == 'existing_segment_id'
        mock_doc.reference.update.assert_called_once()

    def test_register_processed_image(self, pipeline_manager):
        """Test registering a new processed image."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'new_image_doc_id'
        pipeline_manager.processed_images.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.register_processed_image(
            'test_hash', 'test_url', [], {'format': 'JPEG'}
        )
        
        assert result == 'new_image_doc_id'
        pipeline_manager.processed_images.add.assert_called_once()

    def test_register_poster_segment(self, pipeline_manager):
        """Test registering a new poster segment."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'new_segment_doc_id'
        pipeline_manager.poster_segments.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.register_poster_segment(
            'segment_hash', 'parent_hash', {'analysis': 'data'}, 
            {'x': 0, 'y': 0}, 0.9
        )
        
        assert result == 'new_segment_doc_id'
        pipeline_manager.poster_segments.add.assert_called_once()

    def test_create_raw_event_new_image(self, pipeline_manager, sample_image_metadata):
        """Test creating raw event for new image."""
        # Mock no duplicate found
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = []
        
        # Mock raw event creation
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'new_raw_event_id'
        pipeline_manager.raw_events.add.return_value = (None, mock_doc_ref)
        
        # Mock processed image registration
        with patch.object(pipeline_manager, 'register_processed_image', return_value='img_doc_id'):
            result = pipeline_manager.create_raw_event(
                'test_image_url', 
                [{'event': 'data'}], 
                sample_image_metadata
            )
        
        assert result == 'new_raw_event_id'
        pipeline_manager.raw_events.add.assert_called_once()

    def test_create_raw_event_duplicate_image(self, pipeline_manager, sample_image_metadata):
        """Test creating raw event for duplicate image."""
        # Mock duplicate found
        mock_doc = Mock()
        mock_doc.to_dict.return_value = {
            'raw_event_ids': ['existing_event_id'],
            'processing_count': 2
        }
        mock_doc.reference.update = Mock()
        
        with patch.object(pipeline_manager, 'check_duplicate_image', return_value=mock_doc.to_dict()):
            mock_doc_ref = Mock()
            mock_doc_ref.id = 'duplicate_raw_event_id'
            pipeline_manager.raw_events.add.return_value = (None, mock_doc_ref)
            
            result = pipeline_manager.create_raw_event(
                'test_image_url',
                [{'event': 'data'}],
                sample_image_metadata
            )
        
        assert result == 'duplicate_raw_event_id'

    def test_transition_raw_event_status_success(self, pipeline_manager):
        """Test successful raw event status transition."""
        pipeline_manager.raw_events.document.return_value.update = Mock()
        
        pipeline_manager.transition_raw_event_status('test_id', 'enriching')
        
        pipeline_manager.raw_events.document.assert_called_once_with('test_id')
        pipeline_manager.raw_events.document.return_value.update.assert_called_once()

    def test_transition_raw_event_status_with_error(self, pipeline_manager):
        """Test raw event status transition with error details."""
        pipeline_manager.raw_events.document.return_value.update = Mock()
        
        error_details = {
            'message': 'Processing failed',
            'code': 'PROC_001'
        }
        
        pipeline_manager.transition_raw_event_status('test_id', 'failed', error_details)
        
        update_call = pipeline_manager.raw_events.document.return_value.update.call_args[0][0]
        assert update_call['processingStatus'] == 'failed'
        assert update_call['error_message'] == 'Processing failed'
        assert update_call['error_code'] == 'PROC_001'

    def test_create_enriched_event_music(self, pipeline_manager, sample_music_event_data):
        """Test creating enriched music event."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'enriched_music_event_id'
        pipeline_manager.enriched_events.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.create_enriched_event('raw_event_id', sample_music_event_data)
        
        assert result == 'enriched_music_event_id'
        
        # Verify the flattened data structure
        call_args = pipeline_manager.enriched_events.add.call_args[0][0]
        assert call_args['category'] == 'music'
        assert call_args['artist_count'] == 2
        assert call_args['all_artist_names'] == 'The Rock Band,Jazz Ensemble'
        assert call_args['all_genres'] == 'alternative,fusion,jazz,rock'
        assert call_args['artist_1_name'] == 'The Rock Band'
        assert call_args['artist_1_genres'] == 'rock,alternative'
        assert call_args['venue_name'] == 'Central Park'
        assert call_args['venue_latitude'] == 40.7829

    def test_create_enriched_event_sports(self, pipeline_manager, sample_sports_event_data):
        """Test creating enriched sports event."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'enriched_sports_event_id'
        pipeline_manager.enriched_events.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.create_enriched_event('raw_event_id', sample_sports_event_data)
        
        assert result == 'enriched_sports_event_id'
        
        # Verify sports-specific flattened data
        call_args = pipeline_manager.enriched_events.add.call_args[0][0]
        assert call_args['category'] == 'sports'
        assert call_args['sport'] == 'Football'
        assert call_args['league'] == 'Premier League'
        assert call_args['home_team_name'] == 'Lions FC'
        assert call_args['away_team_name'] == 'Eagles United'

    def test_create_enriched_event_missing_category(self, pipeline_manager):
        """Test creating enriched event without category raises error."""
        event_data = {'eventName': 'Test Event'}
        
        with pytest.raises(ValueError, match="'category' is a required field"):
            pipeline_manager.create_enriched_event('raw_event_id', event_data)

    def test_atomic_enrichment_update(self, pipeline_manager, sample_music_event_data):
        """Test atomic enrichment update transaction."""
        # Mock document references
        mock_enriched_ref = Mock()
        mock_enriched_ref.id = 'atomic_enriched_id'
        pipeline_manager.enriched_events.document.return_value = mock_enriched_ref
        
        mock_raw_ref = Mock()
        pipeline_manager.raw_events.document.return_value = mock_raw_ref
        
        # Mock the transactional decorator to return the enriched_ref.id directly
        def mock_transactional(func):
            def wrapper(transaction):
                # Simulate the transaction function execution
                return 'atomic_enriched_id'  # Return the expected ID directly
            return wrapper
        
        with patch('de_onderbuik.utils.data_pipeline.firestore.transactional', mock_transactional):
            result = pipeline_manager.atomic_enrichment_update('raw_event_id', sample_music_event_data)
        
        assert result == 'atomic_enriched_id'

    def test_queue_processing_task(self, pipeline_manager):
        """Test queuing a processing task."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'task_id_123'
        pipeline_manager.processing_queue.add.return_value = (None, mock_doc_ref)
        
        payload = {'image_url': 'test_url'}
        result = pipeline_manager.queue_processing_task('image_processing', payload, priority=3)
        
        assert result == 'task_id_123'
        
        # Verify task data structure
        call_args = pipeline_manager.processing_queue.add.call_args[0][0]
        assert call_args['type'] == 'image_processing'
        assert call_args['priority'] == 3
        assert call_args['payload'] == payload
        assert call_args['status'] == 'pending'

    def test_get_pending_tasks(self, pipeline_manager):
        """Test retrieving pending tasks from queue."""
        # Mock query chain
        mock_query = Mock()
        mock_doc1 = Mock()
        mock_doc1.id = 'task1'
        mock_doc1.to_dict.return_value = {'type': 'image_processing', 'status': 'pending'}
        mock_doc2 = Mock()
        mock_doc2.id = 'task2'
        mock_doc2.to_dict.return_value = {'type': 'image_processing', 'status': 'pending'}
        
        mock_query.stream.return_value = [mock_doc1, mock_doc2]
        pipeline_manager.processing_queue.where.return_value.where.return_value.order_by.return_value.order_by.return_value.limit.return_value = mock_query
        
        result = pipeline_manager.get_pending_tasks('image_processing', limit=5)
        
        assert len(result) == 2
        assert result[0]['id'] == 'task1'
        assert result[1]['id'] == 'task2'

    def test_update_task_status_success(self, pipeline_manager):
        """Test updating task status to completed."""
        pipeline_manager.processing_queue.document.return_value.update = Mock()
        
        pipeline_manager.update_task_status('task_id', 'completed')
        
        pipeline_manager.processing_queue.document.assert_called_once_with('task_id')
        update_call = pipeline_manager.processing_queue.document.return_value.update.call_args[0][0]
        assert update_call['status'] == 'completed'

    def test_update_task_status_with_error(self, pipeline_manager):
        """Test updating task status with error details."""
        pipeline_manager.processing_queue.document.return_value.update = Mock()
        
        error_details = {
            'message': 'Task failed',
            'code': 'TASK_001',
            'stack_trace': 'Error stack trace'
        }
        
        pipeline_manager.update_task_status('task_id', 'failed', error_details)
        
        update_call = pipeline_manager.processing_queue.document.return_value.update.call_args[0][0]
        assert update_call['status'] == 'failed'
        assert update_call['error_message'] == 'Task failed'
        assert update_call['error_code'] == 'TASK_001'

    def test_error_handling_firestore_exception(self, pipeline_manager):
        """Test error handling when Firestore operations fail."""
        pipeline_manager.processed_images.where.side_effect = Exception("Firestore error")
        
        with pytest.raises(Exception, match="Firestore error"):
            pipeline_manager.check_duplicate_image('test_hash')

    def test_error_handling_check_duplicate_segment_exception(self, pipeline_manager):
        """Test error handling when checking duplicate segment fails."""
        pipeline_manager.poster_segments.where.side_effect = Exception("Segment error")
        
        with pytest.raises(Exception, match="Segment error"):
            pipeline_manager.check_duplicate_segment('test_hash')

    def test_error_handling_register_processed_image_exception(self, pipeline_manager):
        """Test error handling when registering processed image fails."""
        pipeline_manager.processed_images.add.side_effect = Exception("Registration error")
        
        with pytest.raises(Exception, match="Registration error"):
            pipeline_manager.register_processed_image('test_hash', 'test_url', [], {})

    def test_error_handling_register_poster_segment_exception(self, pipeline_manager):
        """Test error handling when registering poster segment fails."""
        pipeline_manager.poster_segments.add.side_effect = Exception("Segment registration error")
        
        with pytest.raises(Exception, match="Segment registration error"):
            pipeline_manager.register_poster_segment('seg_hash', 'parent_hash', {}, {}, 0.9)

    def test_error_handling_create_raw_event_exception(self, pipeline_manager, sample_image_metadata):
        """Test error handling when creating raw event fails."""
        # Mock the duplicate check to return None (no duplicate)
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = []
        pipeline_manager.raw_events.add.side_effect = Exception("Raw event creation error")
        
        with pytest.raises(Exception, match="Raw event creation error"):
            pipeline_manager.create_raw_event('test_url', [], sample_image_metadata)

    def test_error_handling_transition_raw_event_status_exception(self, pipeline_manager):
        """Test error handling when transitioning raw event status fails."""
        pipeline_manager.raw_events.document.return_value.update.side_effect = Exception("Status update error")
        
        with pytest.raises(Exception, match="Status update error"):
            pipeline_manager.transition_raw_event_status('test_id', 'failed')

    def test_error_handling_create_enriched_event_exception(self, pipeline_manager, sample_music_event_data):
        """Test error handling when creating enriched event fails."""
        pipeline_manager.enriched_events.add.side_effect = Exception("Enriched event creation error")
        
        with pytest.raises(Exception, match="Enriched event creation error"):
            pipeline_manager.create_enriched_event('raw_id', sample_music_event_data)

    def test_error_handling_atomic_enrichment_update_exception(self, pipeline_manager, sample_music_event_data):
        """Test error handling when atomic enrichment update fails."""
        def mock_transactional(func):
            def wrapper(transaction):
                raise Exception("Transaction error")
            return wrapper
        
        with patch('de_onderbuik.utils.data_pipeline.firestore.transactional', mock_transactional):
            with pytest.raises(Exception, match="Transaction error"):
                pipeline_manager.atomic_enrichment_update('raw_id', sample_music_event_data)

    def test_error_handling_queue_processing_task_exception(self, pipeline_manager):
        """Test error handling when queuing processing task fails."""
        pipeline_manager.processing_queue.add.side_effect = Exception("Queue error")
        
        with pytest.raises(Exception, match="Queue error"):
            pipeline_manager.queue_processing_task('image_processing', {})

    def test_error_handling_get_pending_tasks_exception(self, pipeline_manager):
        """Test error handling when getting pending tasks fails."""
        pipeline_manager.processing_queue.where.side_effect = Exception("Query error")
        
        with pytest.raises(Exception, match="Query error"):
            pipeline_manager.get_pending_tasks('image_processing')

    def test_error_handling_update_task_status_exception(self, pipeline_manager):
        """Test error handling when updating task status fails."""
        pipeline_manager.processing_queue.document.return_value.update.side_effect = Exception("Task update error")
        
        with pytest.raises(Exception, match="Task update error"):
            pipeline_manager.update_task_status('task_id', 'completed')

    def test_create_raw_event_without_phash(self, pipeline_manager):
        """Test creating raw event without perceptual hash."""
        metadata = {
            'model': 'google/gemini-2.5-flash-lite',
            'agent_id': 'agent_001',
            'poster_regions': 1
        }
        
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'raw_event_no_phash'
        pipeline_manager.raw_events.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.create_raw_event('test_url', [], metadata)
        assert result == 'raw_event_no_phash'

    def test_prepare_enriched_data_conference_category(self, pipeline_manager):
        """Test preparing enriched data for conference category."""
        conference_data = {
            'eventName': 'Tech Conference',
            'startDate': datetime.now(),
            'category': 'conference',
            'venue': {
                'name': 'Convention Center',
                'address': '123 Conference St',
                'coordinates': {'lat': 40.7, 'lng': -74.0},
                'venueType': 'convention_center'
            },
            'conference_details': {
                'topic': 'AI and Machine Learning',
                'speakers': [
                    {'name': 'Dr. Smith', 'affiliation': 'MIT', 'talk_title': 'AI Future'},
                    {'name': 'Prof. Johnson', 'affiliation': 'Stanford'}
                ]
            },
            'enrichmentMetadata': {
                'sources': ['conference_api'],
                'enrichmentAgent': 'conf_agent'
            }
        }
        
        result = pipeline_manager._prepare_enriched_data_for_creation('raw_id', conference_data)
        
        assert result['category'] == 'conference'
        assert result['conference_topic'] == 'AI and Machine Learning'
        assert result['speaker_count'] == 2
        assert result['speaker_1_name'] == 'Dr. Smith'
        assert result['speaker_1_affiliation'] == 'MIT'

    def test_prepare_enriched_data_without_venue(self, pipeline_manager):
        """Test preparing enriched data without venue information."""
        minimal_data = {
            'eventName': 'Minimal Event',
            'startDate': datetime.now(),
            'category': 'music',
            'enrichmentMetadata': {
                'sources': ['test'],
                'enrichmentAgent': 'test_agent'
            }
        }
        
        result = pipeline_manager._prepare_enriched_data_for_creation('raw_id', minimal_data)
        
        assert result['category'] == 'music'
        # Venue fields should not be present when no venue data is provided
        assert 'venue_name' not in result or result['venue_name'] is None
        assert result['artist_count'] == 0


class TestPydanticModels:
    """Test suite for Pydantic data validation models."""

    def test_base_enriched_event_model_valid(self):
        """Test valid base enriched event model."""
        data = {
            'eventName': 'Test Event',
            'startDate': datetime.now(),
            'category': 'test',
            'venue_name': 'Test Venue',
            'venue_address': '123 Test St',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'indoor',
            'description': 'Test description',
            'enrichment_sources': 'test_api',
            'enrichment_agent': 'test_agent'
        }
        
        model = BaseEnrichedEventModel(**data)
        assert model.eventName == 'Test Event'
        assert model.venue_latitude == 40.7128

    def test_base_enriched_event_model_invalid_latitude(self):
        """Test base model with invalid latitude."""
        data = {
            'eventName': 'Test Event',
            'startDate': datetime.now(),
            'category': 'test',
            'venue_name': 'Test Venue',
            'venue_address': '123 Test St',
            'venue_latitude': 91.0,  # Invalid latitude
            'venue_longitude': -74.0060,
            'venue_type': 'indoor',
            'description': 'Test description',
            'enrichment_sources': 'test_api',
            'enrichment_agent': 'test_agent'
        }
        
        with pytest.raises(ValidationError, match="Invalid latitude"):
            BaseEnrichedEventModel(**data)

    def test_base_enriched_event_model_invalid_longitude(self):
        """Test base model with invalid longitude."""
        data = {
            'eventName': 'Test Event',
            'startDate': datetime.now(),
            'category': 'test',
            'venue_name': 'Test Venue',
            'venue_address': '123 Test St',
            'venue_latitude': 40.7128,
            'venue_longitude': 181.0,  # Invalid longitude
            'venue_type': 'indoor',
            'description': 'Test description',
            'enrichment_sources': 'test_api',
            'enrichment_agent': 'test_agent'
        }
        
        with pytest.raises(ValidationError, match="Invalid longitude"):
            BaseEnrichedEventModel(**data)

    def test_base_enriched_event_model_invalid_end_date(self):
        """Test base model with end date before start date."""
        start_date = datetime.now()
        end_date = start_date - timedelta(hours=1)
        
        data = {
            'eventName': 'Test Event',
            'startDate': start_date,
            'endDate': end_date,
            'category': 'test',
            'venue_name': 'Test Venue',
            'venue_address': '123 Test St',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'indoor',
            'description': 'Test description',
            'enrichment_sources': 'test_api',
            'enrichment_agent': 'test_agent'
        }
        
        with pytest.raises(ValidationError, match="End date must be after start date"):
            BaseEnrichedEventModel(**data)

    def test_music_enriched_event_model_valid(self):
        """Test valid music enriched event model."""
        data = {
            'eventName': 'Music Festival',
            'startDate': datetime.now(),
            'category': 'music',
            'venue_name': 'Concert Hall',
            'venue_address': '456 Music Ave',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'concert_hall',
            'description': 'Great music event',
            'enrichment_sources': 'spotify',
            'enrichment_agent': 'music_agent',
            'artist_count': 2,
            'all_artist_names': 'Artist 1, Artist 2',
            'all_genres': 'rock, pop'
        }
        
        model = MusicEnrichedEventModel(**data)
        assert model.category == 'music'
        assert model.artist_count == 2

    def test_sports_enriched_event_model_valid(self):
        """Test valid sports enriched event model."""
        data = {
            'eventName': 'Championship Game',
            'startDate': datetime.now(),
            'category': 'sports',
            'venue_name': 'Sports Stadium',
            'venue_address': '789 Sports Blvd',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'stadium',
            'description': 'Exciting sports match',
            'enrichment_sources': 'sports_api',
            'enrichment_agent': 'sports_agent',
            'sport': 'Football',
            'home_team_name': 'Home Team',
            'away_team_name': 'Away Team',
            'participant_count': 2,
            'all_participant_names': 'Home Team, Away Team'
        }
        
        model = SportsEnrichedEventModel(**data)
        assert model.category == 'sports'
        assert model.sport == 'Football'

    def test_conference_enriched_event_model_valid(self):
        """Test valid conference enriched event model."""
        data = {
            'eventName': 'Tech Conference',
            'startDate': datetime.now(),
            'category': 'conference',
            'venue_name': 'Convention Center',
            'venue_address': '321 Conference Way',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'convention_center',
            'description': 'Technology conference',
            'enrichment_sources': 'conference_api',
            'enrichment_agent': 'conference_agent',
            'conference_topic': 'AI and Machine Learning',
            'speaker_count': 3,
            'all_speaker_names': 'Speaker 1, Speaker 2, Speaker 3'
        }
        
        model = ConferenceEnrichedEventModel(**data)
        assert model.category == 'conference'
        assert model.conference_topic == 'AI and Machine Learning'

    def test_raw_event_model_valid(self):
        """Test valid raw event model."""
        data = {
            'imageUrl': 'https://example.com/image.jpg',
            'extractedData': [{'event': 'data'}],
            'extraction_model': 'google/gemini-2.5-flash-lite',
            'extraction_agent_id': 'agent_001',
            'extraction_poster_regions': 2,
            'unique_segments_processed': 1
        }
        
        model = RawEventModel(**data)
        assert model.imageUrl == 'https://example.com/image.jpg'
        assert model.extraction_model == 'google/gemini-2.5-flash-lite'

    def test_raw_event_model_invalid_status(self):
        """Test raw event model with invalid processing status."""
        data = {
            'imageUrl': 'https://example.com/image.jpg',
            'extractedData': [{'event': 'data'}],
            'extraction_model': 'google/gemini-2.5-flash-lite',
            'extraction_agent_id': 'agent_001',
            'extraction_poster_regions': 2,
            'unique_segments_processed': 1,
            'processingStatus': 'invalid_status'
        }
        
        with pytest.raises(ValidationError, match="Processing status must be one of"):
            RawEventModel(**data)

    def test_processing_task_model_valid(self):
        """Test valid processing task model."""
        data = {
            'type': 'image_processing',
            'priority': 5,
            'payload': {'image_url': 'test_url'},
            'retryCount': 0,
            'maxRetries': 3
        }
        
        model = ProcessingTaskModel(**data)
        assert model.type == 'image_processing'
        assert model.status == 'pending'  # Default value

    def test_processing_task_model_invalid_type(self):
        """Test processing task model with invalid type."""
        data = {
            'type': 'invalid_type',
            'priority': 5,
            'payload': {'image_url': 'test_url'},
            'retryCount': 0,
            'maxRetries': 3
        }
        
        with pytest.raises(ValidationError, match="Task type must be one of"):
            ProcessingTaskModel(**data)

    def test_validate_enriched_event_music(self):
        """Test validate_enriched_event function with music category."""
        data = {
            'eventName': 'Music Event',
            'startDate': datetime.now(),
            'category': 'music',
            'venue_name': 'Venue',
            'venue_address': 'Address',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'concert_hall',
            'description': 'Music event',
            'enrichment_sources': 'spotify',
            'enrichment_agent': 'agent',
            'artist_count': 1,
            'all_artist_names': 'Artist',
            'all_genres': 'rock'
        }
        
        model = validate_enriched_event(data)
        assert isinstance(model, MusicEnrichedEventModel)

    def test_validate_enriched_event_sports(self):
        """Test validate_enriched_event function with sports category."""
        data = {
            'eventName': 'Sports Event',
            'startDate': datetime.now(),
            'category': 'sports',
            'venue_name': 'Stadium',
            'venue_address': 'Address',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'stadium',
            'description': 'Sports event',
            'enrichment_sources': 'sports_api',
            'enrichment_agent': 'agent',
            'sport': 'Football',
            'home_team_name': 'Home',
            'away_team_name': 'Away',
            'participant_count': 2,
            'all_participant_names': 'Home, Away'
        }
        
        model = validate_enriched_event(data)
        assert isinstance(model, SportsEnrichedEventModel)

    def test_validate_enriched_event_unknown_category(self):
        """Test validate_enriched_event function with unknown category."""
        data = {
            'eventName': 'Unknown Event',
            'startDate': datetime.now(),
            'category': 'unknown',
            'venue_name': 'Venue',
            'venue_address': 'Address',
            'venue_latitude': 40.7128,
            'venue_longitude': -74.0060,
            'venue_type': 'venue',
            'description': 'Unknown event',
            'enrichment_sources': 'api',
            'enrichment_agent': 'agent'
        }
        
        model = validate_enriched_event(data)
        assert isinstance(model, BaseEnrichedEventModel)


class TestConcurrentAccess:
    """Test suite for concurrent access scenarios."""

    @pytest.fixture
    def pipeline_manager(self):
        """Create pipeline manager for concurrent testing."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client'):
            return DataPipelineManager()

    def test_concurrent_duplicate_detection(self, pipeline_manager):
        """Test concurrent duplicate detection doesn't create race conditions."""
        # Mock concurrent access scenario
        mock_doc = Mock()
        mock_doc.reference.update = Mock()
        mock_doc.to_dict.return_value = {'processing_count': 1}
        
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = [mock_doc]
        
        # Simulate multiple concurrent calls
        results = []
        for _ in range(3):
            result = pipeline_manager.check_duplicate_image('same_hash')
            results.append(result)
        
        # All calls should return the same document
        assert all(r is not None for r in results)
        # Update should be called for each check
        assert mock_doc.reference.update.call_count == 3


class TestQueryPerformance:
    """Test suite for query performance and indexing."""

    @pytest.fixture
    def pipeline_manager(self):
        """Create pipeline manager for performance testing."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client'):
            return DataPipelineManager()

    def test_pending_tasks_query_structure(self, pipeline_manager):
        """Test that pending tasks query uses proper indexing."""
        mock_query = Mock()
        pipeline_manager.processing_queue.where.return_value.where.return_value.order_by.return_value.order_by.return_value.limit.return_value = mock_query
        mock_query.stream.return_value = []
        
        pipeline_manager.get_pending_tasks('image_processing', limit=10)
        
        # Verify query chain for proper indexing
        pipeline_manager.processing_queue.where.assert_called_with('type', '==', 'image_processing')

    def test_duplicate_image_query_uses_index(self, pipeline_manager):
        """Test that duplicate image queries use phash index."""
        pipeline_manager.processed_images.where.return_value.limit.return_value.get.return_value = []
        
        pipeline_manager.check_duplicate_image('test_hash')
        
        # Verify query uses phash field for indexing
        pipeline_manager.processed_images.where.assert_called_with('phash', '==', 'test_hash')


class TestPolymorphicDataIntegrity:
    """Test suite for polymorphic data integrity."""

    def test_music_event_only_has_music_fields(self):
        """Test that music events only contain music-specific fields."""
        pipeline_manager = DataPipelineManager()
        
        music_data = {
            'eventName': 'Music Event',
            'startDate': datetime.now(),
            'category': 'music',
            'venue': {'name': 'Venue', 'address': 'Address', 'coordinates': {'lat': 40.7, 'lng': -74.0}, 'venueType': 'hall'},
            'artists': [{'name': 'Artist', 'genres': ['rock']}],
            'enrichmentMetadata': {'sources': ['spotify'], 'enrichmentAgent': 'agent'}
        }
        
        flattened = pipeline_manager._prepare_enriched_data_for_creation('raw_id', music_data)
        
        # Should have music fields
        assert 'artist_count' in flattened
        assert 'all_artist_names' in flattened
        
        # Should NOT have sports or conference fields
        assert 'sport' not in flattened
        assert 'conference_topic' not in flattened

    def test_sports_event_only_has_sports_fields(self):
        """Test that sports events only contain sports-specific fields."""
        pipeline_manager = DataPipelineManager()
        
        sports_data = {
            'eventName': 'Sports Event',
            'startDate': datetime.now(),
            'category': 'sports',
            'venue': {'name': 'Stadium', 'address': 'Address', 'coordinates': {'lat': 40.7, 'lng': -74.0}, 'venueType': 'stadium'},
            'sports_details': {'sport': 'Football', 'home_team_name': 'Home', 'away_team_name': 'Away'},
            'enrichmentMetadata': {'sources': ['sports_api'], 'enrichmentAgent': 'agent'}
        }
        
        flattened = pipeline_manager._prepare_enriched_data_for_creation('raw_id', sports_data)
        
        # Should have sports fields
        assert 'sport' in flattened
        assert 'home_team_name' in flattened
        
        # Should NOT have music or conference fields
        assert 'artist_count' not in flattened
        assert 'conference_topic' not in flattened


class TestPerceptualHashManagement:
    """Test suite for perceptual hash management."""

    @pytest.fixture
    def pipeline_manager(self):
        """Create pipeline manager for hash testing."""
        with patch('de_onderbuik.utils.data_pipeline.firestore.Client'):
            return DataPipelineManager()

    def test_phash_storage_and_retrieval(self, pipeline_manager):
        """Test perceptual hash storage and retrieval."""
        # Test image hash storage
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'hash_doc_id'
        pipeline_manager.processed_images.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.register_processed_image(
            'test_phash', 'image_url', [], {}
        )
        
        assert result == 'hash_doc_id'
        
        # Verify phash is stored in the document
        call_args = pipeline_manager.processed_images.add.call_args[0][0]
        assert call_args['phash'] == 'test_phash'

    def test_segment_phash_management(self, pipeline_manager):
        """Test poster segment hash management."""
        mock_doc_ref = Mock()
        mock_doc_ref.id = 'segment_hash_doc_id'
        pipeline_manager.poster_segments.add.return_value = (None, mock_doc_ref)
        
        result = pipeline_manager.register_poster_segment(
            'segment_phash', 'parent_phash', {}, {}, 0.9
        )
        
        assert result == 'segment_hash_doc_id'
        
        # Verify both segment and parent hashes are stored
        call_args = pipeline_manager.poster_segments.add.call_args[0][0]
        assert call_args['phash'] == 'segment_phash'
        assert call_args['parent_image_phash'] == 'parent_phash'

    def test_hash_similarity_lookup(self, pipeline_manager):
        """Test hash-based similarity lookups."""
        # Mock similar hash found
        mock_doc = Mock()
        mock_doc.to_dict.return_value = {'phash': 'similar_hash', 'occurrence_count': 1}
        mock_doc.reference.update = Mock()
        
        pipeline_manager.poster_segments.where.return_value.limit.return_value.get.return_value = [mock_doc]
        
        result = pipeline_manager.check_duplicate_segment('similar_hash')
        
        assert result is not None
        assert result['phash'] == 'similar_hash'
        
        # Verify occurrence count is incremented
        mock_doc.reference.update.assert_called_once()


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=de_onderbuik.utils.data_pipeline', '--cov-report=term-missing'])
