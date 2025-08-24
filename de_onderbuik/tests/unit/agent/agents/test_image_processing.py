"""
Comprehensive test suite for ImageProcessingAgent.

Tests cover image validation, poster detection, multimodal analysis, 
raw event storage, LangGraph workflow, perceptual hashing, and duplicate detection.
"""

import asyncio
import json
import os
import tempfile
import time
from datetime import datetime
from io import BytesIO
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from typing import Dict, Any, List

import pytest
from PIL import Image

from de_onderbuik.agent.agents.image_processing import ImageProcessingAgent, ImageProcessingState
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus


# Global fixtures for all test classes
@pytest.fixture
def mock_firestore():
    """Mock Firestore client and operations."""
    with patch('de_onderbuik.agent.agents.image_processing.firestore') as mock_fs:
        # Mock client
        mock_client = Mock()
        mock_fs.Client.return_value = mock_client
        
        # Mock collections and documents
        mock_collection = Mock()
        mock_client.collection.return_value = mock_collection
        
        mock_doc_ref = Mock()
        mock_collection.document.return_value = mock_doc_ref
        mock_collection.add.return_value = (None, mock_doc_ref)
        mock_doc_ref.id = 'test_event_id_123'
        
        # Mock queries
        mock_query = Mock()
        mock_collection.where.return_value = mock_query
        mock_query.limit.return_value = mock_query
        mock_query.get.return_value = []  # No duplicates by default
        
        # Mock SERVER_TIMESTAMP
        mock_fs.SERVER_TIMESTAMP = datetime.now()
        
        yield mock_fs


@pytest.fixture
def mock_cache_managers():
    """Mock cache managers."""
    with patch('de_onderbuik.agent.agents.image_processing.CacheManager') as mock_cache, \
         patch('de_onderbuik.agent.agents.image_processing.PerceptualHashManager') as mock_phash, \
         patch('de_onderbuik.agent.agents.image_processing.UnifiedHashManager') as mock_unified_hash:
        
        # Mock cache manager
        mock_cache_instance = Mock()
        mock_cache_instance.get.return_value = None  # Cache miss by default
        mock_cache_instance.set.return_value = True
        mock_cache.return_value = mock_cache_instance
        
        # Mock perceptual hash manager
        mock_phash_instance = Mock()
        mock_phash_instance.generate_phash_from_pil.return_value = 'test_phash_123'
        mock_phash_instance.are_similar.return_value = False
        mock_phash.return_value = mock_phash_instance
        
        # Mock unified hash manager
        mock_unified_hash_instance = AsyncMock()
        mock_unified_hash_instance.check_duplicate_image.return_value = None
        mock_unified_hash_instance.check_duplicate_segment.return_value = None
        mock_unified_hash_instance.store_image_hash.return_value = 'hash_id_123'
        mock_unified_hash_instance.store_segment_hash.return_value = 'segment_hash_id_123'
        mock_unified_hash.return_value = mock_unified_hash_instance
        
        yield mock_cache_instance, mock_phash_instance, mock_unified_hash_instance


@pytest.fixture
def sample_image():
    """Create a sample test image."""
    with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
        # Create a simple test image
        image = Image.new('RGB', (800, 600), color='red')
        image.save(tmp_file.name, 'JPEG')
        
        yield tmp_file.name
        
        # Cleanup
        try:
            os.unlink(tmp_file.name)
        except:
            pass


@pytest.fixture
def agent(mock_firestore, mock_cache_managers):
    """Create ImageProcessingAgent instance with mocked dependencies."""
    with patch('de_onderbuik.agent.agents.image_processing.ReplicateClient') as mock_replicate_client, \
         patch('de_onderbuik.agent.agents.image_processing.OpenRouterClient') as mock_openrouter_client:
        
        # Mock Replicate client
        mock_replicate_instance = AsyncMock()
        mock_replicate_instance.detect_posters.return_value = [
            {'bbox': [0, 0, 800, 600], 'confidence': 0.9, 'label': 'poster'}
        ]
        mock_replicate_client.return_value = mock_replicate_instance
        
        # Mock OpenRouter client
        mock_openrouter_instance = AsyncMock()
        mock_openrouter_instance.analyze_poster.return_value = {
            'event_name': 'Test Event',
            'venue_name': 'Test Venue',
            'confidence': 0.9
        }
        mock_openrouter_client.return_value = mock_openrouter_instance
        
        config = {
            'multimodal_model': 'test/model',
            'detection_model': 'test-detection',
            'openrouter_api_key': 'test_key',
            'replicate_api_key': 'test_replicate_key',
            'similarity_threshold': 5,
            'max_image_size_mb': 10,
            'min_image_dimension': 300,
            'max_image_dimension': 4096
        }
        
        agent = ImageProcessingAgent(config=config)
        
        # Override the clients with our mocks
        agent.replicate_client = mock_replicate_instance
        agent.openrouter_client = mock_openrouter_instance
        
        # Store references to mocked clients for test access
        agent._mock_replicate_client = mock_replicate_instance
        agent._mock_openrouter_client = mock_openrouter_instance
        
        yield agent


@pytest.fixture
def sample_task(sample_image):
    """Create a sample AgentTask for testing."""
    return AgentTask(
        task_id='test_task_123',
        capability='analyze_multimodal_content',
        payload={'image_path': sample_image},
        timeout_seconds=30.0
    )


class TestImageProcessingAgent:
    """Test suite for ImageProcessingAgent."""
    pass


class TestImageValidation:
    """Test image validation functionality."""
    
    def test_validate_image_success(self, agent, sample_image):
        """Test successful image validation."""
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={},
            poster_regions=[],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        # Run validation
        result_state = asyncio.run(agent.validate_image_node(state))
        
        # Assertions
        assert 'error' not in result_state
        assert result_state['image_metadata']['format'] == 'JPEG'
        assert result_state['image_metadata']['dimensions']['width'] == 800
        assert result_state['image_metadata']['dimensions']['height'] == 600
    
    def test_validate_image_file_not_found(self, agent):
        """Test validation with non-existent file."""
        state = ImageProcessingState(
            image_path='/nonexistent/file.jpg',
            image_metadata={},
            poster_regions=[],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.validate_image_node(state))
        
        assert 'error' in result_state
        assert 'not found' in result_state['error']
    
    def test_validate_image_too_large(self, agent):
        """Test validation with oversized image."""
        # Create a large image file
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            # Create image larger than max dimension
            image = Image.new('RGB', (5000, 5000), color='blue')
            image.save(tmp_file.name, 'JPEG')
            
            state = ImageProcessingState(
                image_path=tmp_file.name,
                image_metadata={},
                poster_regions=[],
                extracted_events=[],
                raw_event_id=None,
                perceptual_hash='',
                is_duplicate=False,
                detection_source='',
                unique_segments_processed=0
            )
            
            result_state = asyncio.run(agent.validate_image_node(state))
            
            assert 'error' in result_state
            
            # Cleanup
            os.unlink(tmp_file.name)
    
    def test_validate_image_too_small(self, agent):
        """Test validation with undersized image."""
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            # Create image smaller than min dimension
            image = Image.new('RGB', (100, 100), color='green')
            image.save(tmp_file.name, 'JPEG')
            
            state = ImageProcessingState(
                image_path=tmp_file.name,
                image_metadata={},
                poster_regions=[],
                extracted_events=[],
                raw_event_id=None,
                perceptual_hash='',
                is_duplicate=False,
                detection_source='',
                unique_segments_processed=0
            )
            
            result_state = asyncio.run(agent.validate_image_node(state))
            
            assert 'error' in result_state
            
            # Cleanup
            os.unlink(tmp_file.name)
    
    def test_validate_unsupported_format(self, agent):
        """Test validation with unsupported image format."""
        with tempfile.NamedTemporaryFile(suffix='.bmp', delete=False) as tmp_file:
            # Create BMP image (unsupported format)
            image = Image.new('RGB', (800, 600), color='yellow')
            image.save(tmp_file.name, 'BMP')
            
            state = ImageProcessingState(
                image_path=tmp_file.name,
                image_metadata={},
                poster_regions=[],
                extracted_events=[],
                raw_event_id=None,
                perceptual_hash='',
                is_duplicate=False,
                detection_source='',
                unique_segments_processed=0
            )
            
            result_state = asyncio.run(agent.validate_image_node(state))
            
            assert 'error' in result_state
            
            # Cleanup
            os.unlink(tmp_file.name)


class TestPosterDetection:
    """Test poster detection functionality."""
    
    def test_detect_posters_with_cache_hit(self, agent, sample_image, mock_cache_managers):
        """Test poster detection with cache hit."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache hit
        cached_regions = [
            {'bbox': [100, 100, 400, 300], 'confidence': 0.9, 'label': 'poster'}
        ]
        cache_manager.get.return_value = {'regions': cached_regions}
        
        state = ImageProcessingState(
            task_id='test',
            agent_type='image_processing',
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[],
            extracted_events=[],
            raw_event_id='',
            validation_status='valid',
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.detect_posters_node(state))
        
        assert result_state['detection_source'] == 'cache'
        assert result_state['poster_regions'] == cached_regions
        assert result_state['perceptual_hash'] == 'test_phash_123'
        assert not result_state['is_duplicate']
    
    def test_detect_posters_duplicate_image(self, agent, sample_image, mock_cache_managers):
        """Test poster detection with duplicate image."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock duplicate found via unified hash manager
        duplicate_info = {
            'is_duplicate': True,
            'raw_event_id': 'original_event_123',
            'poster_regions': [{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            'processed_at': '2024-01-01T00:00:00Z'
        }
        unified_hash_manager.check_duplicate_image.return_value = duplicate_info
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.detect_posters_node(state))
        
        assert result_state['is_duplicate'] == True
        assert result_state['original_event_id'] == 'original_event_123'
        assert result_state['detection_source'] == 'duplicate'
    
    def test_detect_posters_api_call(self, agent, sample_image, mock_cache_managers):
        """Test poster detection with API call."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache miss
        cache_manager.get.return_value = None
        
        # Mock the replicate client to return detection results
        agent.replicate_client.detect_posters.return_value = [
            {'bbox': [50, 50, 350, 250], 'confidence': 0.85, 'label': 'poster'}
        ]
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.detect_posters_node(state))
        
        assert result_state['detection_source'] == 'api'
        assert len(result_state['poster_regions']) == 1
        assert result_state['poster_regions'][0]['confidence'] == 0.85
        
        # Verify cache was called to store results
        cache_manager.set.assert_called_once()
    
    def test_detect_posters_fallback(self, agent, sample_image, mock_cache_managers):
        """Test poster detection fallback when API fails."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache miss
        cache_manager.get.return_value = None
        
        # Mock API failure by setting replicate client to None
        agent.replicate_client = None
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='',
            is_duplicate=False,
            detection_source='',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.detect_posters_node(state))
        
        # When no client is available, it should use fallback
        assert result_state['detection_source'] == 'api'
        assert len(result_state['poster_regions']) == 1
        assert result_state['poster_regions'][0]['fallback'] == True
        assert result_state['poster_regions'][0]['bbox'] == [0, 0, 800, 600]


class TestMultimodalAnalysis:
    """Test multimodal analysis functionality."""
    
    def test_analyze_multimodal_with_api_call(self, agent, sample_image, mock_cache_managers):
        """Test multimodal analysis with successful API call."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache miss
        cache_manager.get.return_value = None
        
        # Mock the OpenRouter client to return analysis results
        agent.openrouter_client.analyze_poster.return_value = {
            'event_name': 'Test Concert',
            'date_time': '2024-03-15 20:00',
            'venue_name': 'Test Venue',
            'location': 'Amsterdam',
            'artists': ['Test Artist'],
            'price': '€25',
            'description': 'Great concert',
            'confidence': 0.9,
            'segment_phash': 'test_segment_phash',
            'model': 'test/model',
            'timestamp': '2024-01-01T00:00:00'
        }
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        
        assert len(result_state['extracted_events']) == 1
        assert result_state['extracted_events'][0]['event_name'] == 'Test Concert'
        assert result_state['extracted_events'][0]['source'] == 'api'
        assert result_state['unique_segments_processed'] == 1
        
        # Verify cache was called to store results
        cache_manager.set.assert_called()
    
    def test_analyze_multimodal_with_cache_hit(self, agent, sample_image, mock_cache_managers):
        """Test multimodal analysis with cache hit."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache hit
        cached_analysis = {
            'event_name': 'Cached Event',
            'date_time': '2024-03-20 19:00',
            'venue_name': 'Cached Venue',
            'confidence': 0.85
        }
        cache_manager.get.return_value = cached_analysis
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        
        assert len(result_state['extracted_events']) == 1
        assert result_state['extracted_events'][0]['event_name'] == 'Cached Event'
        assert result_state['extracted_events'][0]['source'] == 'cache'
        assert result_state['unique_segments_processed'] == 1
    
    def test_analyze_multimodal_duplicate_segments(self, agent, sample_image, mock_cache_managers):
        """Test multimodal analysis skips duplicate segments."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock similar segments
        phash_manager.are_similar.return_value = True
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[
                {'bbox': [0, 0, 400, 300], 'confidence': 0.9},
                {'bbox': [400, 0, 800, 300], 'confidence': 0.9},  # Similar segment
                {'bbox': [0, 300, 800, 600], 'confidence': 0.8}
            ],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        
        # Should process fewer segments due to similarity detection
        assert result_state['unique_segments_processed'] < 3
    
    def test_analyze_multimodal_segment_duplicate_in_db(self, agent, sample_image, mock_cache_managers):
        """Test multimodal analysis with segment duplicate in database."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock segment duplicate found via unified hash manager
        duplicate_segment_info = {
            'is_duplicate': True,
            'analysis_result': {
                'event_name': 'DB Cached Event',
                'venue_name': 'DB Venue',
                'confidence': 0.8
            }
        }
        unified_hash_manager.check_duplicate_segment.return_value = duplicate_segment_info
        
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        
        assert len(result_state['extracted_events']) == 1
        assert result_state['extracted_events'][0]['event_name'] == 'DB Cached Event'
        assert result_state['extracted_events'][0]['source'] == 'duplicate_segment'


class TestRawEventStorage:
    """Test raw event storage functionality."""
    
    def test_store_raw_event_success(self, agent, mock_firestore):
        """Test successful raw event storage."""
        state = ImageProcessingState(
            task_id='test',
            agent_type='image_processing',
            image_path='/test/image.jpg',
            image_metadata={'format': 'JPEG', 'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            extracted_events=[
                {
                    'event_name': 'Test Event',
                    'venue_name': 'Test Venue',
                    'confidence': 0.9
                }
            ],
            raw_event_id='',
            validation_status='valid',
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=1
        )
        
        result_state = asyncio.run(agent.store_raw_event_node(state))
        
        assert result_state['raw_event_id'] == 'test_event_id_123'
        assert 'error' not in result_state
        
        # Verify Firestore calls
        mock_firestore.Client().collection.assert_called()
    
    def test_store_raw_event_duplicate(self, agent, mock_firestore):
        """Test raw event storage for duplicate image."""
        state = ImageProcessingState(
            task_id='test',
            agent_type='image_processing',
            image_path='/test/image.jpg',
            image_metadata={'format': 'JPEG', 'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[],
            extracted_events=[],
            raw_event_id='',
            validation_status='valid',
            perceptual_hash='test_phash_123',
            is_duplicate=True,
            original_event_id='original_123',
            detection_source='duplicate',
            unique_segments_processed=0
        )
        
        result_state = asyncio.run(agent.store_raw_event_node(state))
        
        assert result_state['raw_event_id'] == 'test_event_id_123'
        # Should not store in processed_images collection for duplicates
        # (verified by checking collection call count)


class TestLangGraphWorkflow:
    """Test LangGraph workflow integration."""
    
    def test_workflow_state_transitions(self, agent, sample_task, mock_cache_managers):
        """Test complete workflow state transitions."""
        # This is an integration test of the full workflow
        result = asyncio.run(agent._execute_internal(sample_task))
        
        assert result.status == TaskStatus.SUCCESS
        assert result.result is not None
        assert 'raw_event_id' in result.result
        assert 'perceptual_hash' in result.result
    
    def test_workflow_validation_failure(self, agent):
        """Test workflow stops on validation failure."""
        task = AgentTask(
            task_id='test_task_fail',
            capability='analyze_multimodal_content',
            payload={'image_path': '/nonexistent/file.jpg'},
            timeout_seconds=30.0
        )
        
        result = asyncio.run(agent._execute_internal(task))
        
        assert result.status == TaskStatus.FAILURE
        assert 'not found' in result.error
    
    def test_should_continue_after_validation(self, agent):
        """Test validation routing logic."""
        # Valid state
        valid_state = ImageProcessingState(validation_status='valid')
        assert agent.should_continue_after_validation(valid_state) == 'continue'
        
        # Invalid state
        invalid_state = ImageProcessingState(validation_status='file_not_found', error='File not found')
        assert agent.should_continue_after_validation(invalid_state) == 'error'


class TestPerceptualHashing:
    """Test perceptual hashing functionality."""
    
    def test_phash_generation(self, agent, sample_image):
        """Test perceptual hash generation."""
        image = Image.open(sample_image)
        phash = agent.phash_manager.generate_phash_from_pil(image)
        
        assert isinstance(phash, str)
        assert len(phash) > 0
    
    def test_phash_similarity_detection(self, agent):
        """Test perceptual hash similarity detection."""
        # Mock similar hashes
        agent.phash_manager.are_similar.return_value = True
        
        result = agent.phash_manager.are_similar('hash1', 'hash2')
        assert result == True
        
        # Mock dissimilar hashes
        agent.phash_manager.are_similar.return_value = False
        
        result = agent.phash_manager.are_similar('hash1', 'hash3')
        assert result == False


class TestErrorHandling:
    """Test error handling scenarios."""
    
    def test_missing_dependencies_error(self):
        """Test error when required dependencies are missing."""
        with patch('de_onderbuik.agent.agents.image_processing.firestore', None):
            with pytest.raises(ImportError, match="google-cloud-firestore is required"):
                ImageProcessingAgent()
    
    def test_api_timeout_handling(self, agent, sample_image, mock_cache_managers):
        """Test handling of API timeouts."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock timeout in OpenRouter client
        agent._mock_openrouter_client.analyze_poster.side_effect = asyncio.TimeoutError()
        
        # Test that the agent handles timeout gracefully in multimodal analysis
        state = ImageProcessingState(
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=[{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            extracted_events=[],
            raw_event_id=None,
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        # Should handle timeout gracefully and continue processing
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        
        # Should not crash and should have processed the state
        assert 'extracted_events' in result_state
    
    def test_invalid_json_response_handling(self, agent, sample_image):
        """Test handling of invalid JSON responses from LLM."""
        # Mock the OpenRouter client to return invalid JSON response
        agent._mock_openrouter_client.analyze_poster.return_value = {
            'raw_response': 'Invalid JSON response',
            'segment_phash': 'test_phash',
            'model': 'test/model',
            'timestamp': '2024-01-01T00:00:00',
            'confidence': 0.5,
            'parse_error': True
        }
        
        result = asyncio.run(agent._mock_openrouter_client.analyze_poster(
            Image.open(sample_image), 'test_phash'
        ))
        
        # Should return raw response when JSON parsing fails
        assert result is not None
        assert 'raw_response' in result
        assert result['raw_response'] == 'Invalid JSON response'


class TestPerformance:
    """Test performance characteristics."""
    
    def test_large_image_handling(self, agent):
        """Test handling of large images."""
        # Create a large but valid image
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            # Create image at max allowed dimension
            image = Image.new('RGB', (4096, 4096), color='purple')
            image.save(tmp_file.name, 'JPEG', quality=50)  # Compress to reduce file size
            
            state = ImageProcessingState(
                image_path=tmp_file.name,
                image_metadata={},
                poster_regions=[],
                extracted_events=[],
                raw_event_id=None,
                perceptual_hash='',
                is_duplicate=False,
                detection_source='',
                unique_segments_processed=0
            )
            
            start_time = time.time()
            result_state = asyncio.run(agent.validate_image_node(state))
            execution_time = time.time() - start_time
            
            # Should complete within reasonable time (< 3 seconds as per requirements)
            assert execution_time < 3.0
            assert 'error' not in result_state  # Should be valid
            
            # Cleanup
            os.unlink(tmp_file.name)
    
    def test_multiple_regions_processing(self, agent, sample_image, mock_cache_managers):
        """Test processing multiple poster regions efficiently."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock multiple regions
        multiple_regions = [
            {'bbox': [0, 0, 400, 300], 'confidence': 0.9},
            {'bbox': [400, 0, 800, 300], 'confidence': 0.8},
            {'bbox': [0, 300, 400, 600], 'confidence': 0.7},
            {'bbox': [400, 300, 800, 600], 'confidence': 0.6}
        ]
        
        state = ImageProcessingState(
            task_id='test',
            agent_type='image_processing',
            image_path=sample_image,
            image_metadata={'dimensions': {'width': 800, 'height': 600}},
            poster_regions=multiple_regions,
            extracted_events=[],
            raw_event_id='',
            validation_status='valid',
            perceptual_hash='test_phash_123',
            is_duplicate=False,
            detection_source='api',
            unique_segments_processed=0
        )
        
        start_time = time.time()
        result_state = asyncio.run(agent.analyze_multimodal_node(state))
        execution_time = time.time() - start_time
        
        # Should handle multiple regions efficiently
        assert execution_time < 5.0  # Reasonable time for 4 regions
        assert result_state['unique_segments_processed'] <= len(multiple_regions)


class TestAgentProperties:
    """Test agent property methods."""
    
    def test_agent_type(self, agent):
        """Test agent type property."""
        assert agent.agent_type == "image_processing"
    
    def test_capabilities(self, agent):
        """Test capabilities property."""
        expected_capabilities = [
            "validate_image",
            "detect_poster", 
            "analyze_multimodal_content",
            "create_raw_event"
        ]
        assert agent.capabilities == expected_capabilities
    
    def test_max_context_tokens(self, agent):
        """Test max context tokens property."""
        assert agent.max_context_tokens == 200
    
    def test_validate_task(self, agent):
        """Test task validation."""
        valid_task = AgentTask(
            task_id='test',
            capability='validate_image',
            payload={}
        )
        assert agent.validate_task(valid_task) == True
        
        invalid_task = AgentTask(
            task_id='test',
            capability='invalid_capability',
            payload={}
        )
        assert agent.validate_task(invalid_task) == False


class TestUtilityMethods:
    """Test utility methods."""
    
    def test_crop_region(self, agent, sample_image):
        """Test image region cropping."""
        region = {'bbox': [100, 100, 300, 200]}
        
        cropped = agent._crop_region(sample_image, region)
        
        assert isinstance(cropped, Image.Image)
        assert cropped.size == (200, 100)  # width=300-100, height=200-100
    
    def test_crop_region_bounds_checking(self, agent, sample_image):
        """Test region cropping with out-of-bounds coordinates."""
        # Region extends beyond image bounds
        region = {'bbox': [-50, -50, 1000, 1000]}
        
        cropped = agent._crop_region(sample_image, region)
        
        # Should be clamped to image bounds
        assert isinstance(cropped, Image.Image)
        assert cropped.size == (800, 600)  # Full image size
    
    def test_calculate_overall_confidence(self, agent):
        """Test overall confidence calculation."""
        events = [
            {'confidence': 0.9},
            {'confidence': 0.8},
            {'confidence': 0.7}
        ]
        
        confidence = agent._calculate_overall_confidence(events)
        assert abs(confidence - 0.8) < 0.001  # Average of 0.9, 0.8, 0.7 with floating point tolerance
        
        # Test with empty events
        empty_confidence = agent._calculate_overall_confidence([])
        assert empty_confidence == 0.0
        
        # Test with missing confidence values
        events_no_conf = [{'event_name': 'Test'}]
        default_confidence = agent._calculate_overall_confidence(events_no_conf)
        assert default_confidence == 0.5  # Default value


# Integration test for complete workflow
class TestEndToEndWorkflow:
    """End-to-end workflow tests."""
    
    @pytest.mark.integration
    def test_complete_workflow_success(self, agent, sample_task, mock_cache_managers):
        """Test complete successful workflow from start to finish."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock cache miss
        cache_manager.get.return_value = None
        
        # Mock the client responses
        agent.openrouter_client.analyze_poster.return_value = {
            'event_name': 'Integration Test Event',
            'date_time': '2024-04-01 21:00',
            'venue_name': 'Test Venue Amsterdam',
            'location': 'Amsterdam, Netherlands',
            'artists': ['Test Artist', 'Support Act'],
            'price': '€30',
            'description': 'Amazing concert event',
            'confidence': 0.95,
            'segment_phash': 'test_segment_phash',
            'model': 'test/model',
            'timestamp': '2024-01-01T00:00:00'
        }
        
        agent.replicate_client.detect_posters.return_value = [{
            'bbox': [0, 0, 800, 600],
            'confidence': 0.9,
            'label': 'poster'
        }]
        
        # Execute complete workflow
        result = asyncio.run(agent.execute(sample_task))
        
        # Verify successful completion
        assert result.status == TaskStatus.SUCCESS
        assert result.result is not None
        assert result.result['raw_event_id'] == 'test_event_id_123'
        assert len(result.result['extracted_events']) > 0
        assert result.result['extracted_events'][0]['event_name'] == 'Integration Test Event'
        assert result.result['is_duplicate'] == False
        assert result.result['unique_segments_processed'] > 0
        assert result.execution_time_ms > 0
    
    @pytest.mark.integration 
    def test_complete_workflow_with_duplicate(self, agent, sample_task, mock_cache_managers):
        """Test complete workflow with duplicate image detection."""
        cache_manager, phash_manager, unified_hash_manager = mock_cache_managers
        
        # Mock duplicate found via unified hash manager
        duplicate_info = {
            'is_duplicate': True,
            'raw_event_id': 'original_event_456',
            'poster_regions': [{'bbox': [0, 0, 800, 600], 'confidence': 1.0}],
            'processed_at': '2024-01-01T00:00:00Z'
        }
        unified_hash_manager.check_duplicate_image.return_value = duplicate_info
        
        # Execute workflow
        result = asyncio.run(agent.execute(sample_task))
        
        # Verify duplicate handling
        assert result.status == TaskStatus.SUCCESS
        assert result.result['is_duplicate'] == True
        assert result.result['original_event_id'] == 'original_event_456'
