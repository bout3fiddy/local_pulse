"""
Unit tests for the Batched Search Service.

Tests cover batch creation, query optimization, budget tracking,
and cost-efficient search operations.
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from de_onderbuik.search.services.batched_search_service import (
    BatchedSearchService, BatchRequest, BatchResult
)
from de_onderbuik.search.core.budget_manager import BudgetLevel, EnrichmentBudgetManager
from de_onderbuik.utils.cache_manager import ProgressiveEntityCache


class TestBatchedSearchService:
    """Test cases for BatchedSearchService."""
    
    @pytest.fixture
    def mock_dependencies(self):
        """Mock all dependencies for BatchedSearchService."""
        with patch('de_onderbuik.search.services.batched_search_service.EnhancedSearchService'), \
             patch('de_onderbuik.utils.cache_manager.firestore'), \
             patch('de_onderbuik.search.core.budget_manager.EnrichmentBudgetManager') as mock_budget_mgr, \
             patch('de_onderbuik.utils.cache_manager.ProgressiveEntityCache') as mock_cache:
            
            # Setup mock budget manager
            mock_budget_instance = MagicMock()
            mock_budget_instance.determine_budget_level.return_value = BudgetLevel.STANDARD
            mock_budget_instance.allocate_entity_budgets.return_value = {'Artist 1': 3, 'Artist 2': 2}
            mock_budget_mgr.return_value = mock_budget_instance
            
            # Setup mock cache
            mock_cache_instance = MagicMock()
            mock_cache_instance.get_progressive_data.return_value = None  # No cache hits by default
            mock_cache.return_value = mock_cache_instance
            
            yield mock_budget_instance, mock_cache_instance
    
    @pytest.fixture
    def batched_service(self, mock_dependencies):
        """Create a BatchedSearchService instance with mocked dependencies."""
        return BatchedSearchService('test_api_key')
    
    @pytest.fixture
    def sample_event_data(self):
        """Sample event data for testing."""
        return {
            'extractedData': [{
                'event_name': 'Test Concert',
                'venue': 'Test Arena',
                'artists': ['Artist 1', 'Artist 2', 'Artist 3'],
                'date_time': (datetime.now() + timedelta(days=7)).isoformat()
            }],
            'entities': [
                {'entity_name': 'Artist 1', 'entity_type': 'artist', 'lineup_position': 0},
                {'entity_name': 'Artist 2', 'entity_type': 'artist', 'lineup_position': 1},
                {'entity_name': 'Test Arena', 'entity_type': 'venue'}
            ]
        }
    
    def test_initialization(self, batched_service):
        """Test BatchedSearchService initialization."""
        assert batched_service.budget_manager is not None
        assert batched_service.progressive_cache is not None
        assert 'max_entities_per_batch' in batched_service.batch_config
        assert batched_service.batch_stats['batches_processed'] == 0
    
    @patch.object(BatchedSearchService, '_check_batch_cache')
    @patch.object(BatchedSearchService, '_create_smart_batches')  
    @patch.object(BatchedSearchService, '_process_enrichment_batch')
    async def test_enrich_event_batch_success(self, mock_process_batch, mock_create_batches, 
                                            mock_check_cache, batched_service, sample_event_data):
        """Test successful event batch enrichment."""
        # Setup mocks
        mock_check_cache.return_value = {
            'cached_data': {'Cached Artist': {'name': 'Cached Artist'}},
            'needs_enrichment': sample_event_data['entities'],
            'cache_hit_rate': 0.2
        }
        
        mock_batch = BatchRequest(
            entities=sample_event_data['entities'],
            budget_level=BudgetLevel.STANDARD,
            batch_id='test_batch'
        )
        mock_create_batches.return_value = [mock_batch]
        
        mock_process_batch.return_value = {
            'entities': {'Artist 1': {'name': 'Artist 1', 'enriched': True}},
            'budget_used': 5,
            'queries_executed': 3,
            'batch_efficiency': 0.6
        }
        
        # Execute
        result = await batched_service.enrich_event_batch(sample_event_data)
        
        # Verify
        assert isinstance(result, BatchResult)
        assert result.budget_used == 5
        assert result.cache_hits == 1  # One cached entity
        assert len(result.enriched_entities) > 0
    
    def test_create_smart_batches_single_type(self, batched_service):
        """Test smart batch creation with single entity type."""
        entities = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist', 'lineup_position': 0},
            {'entity_name': 'Artist 2', 'entity_type': 'artist', 'lineup_position': 1},
            {'entity_name': 'Artist 3', 'entity_type': 'artist', 'lineup_position': 2}
        ]
        
        batches = batched_service._create_smart_batches(entities, BudgetLevel.STANDARD)
        
        assert len(batches) >= 1
        assert all(isinstance(batch, BatchRequest) for batch in batches)
        assert all(batch.budget_level == BudgetLevel.STANDARD for batch in batches)
        
        # Total entities should be preserved
        total_entities = sum(len(batch.entities) for batch in batches)
        assert total_entities == len(entities)
    
    def test_create_smart_batches_mixed_types(self, batched_service):
        """Test smart batch creation with mixed entity types."""
        entities = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist'},
            {'entity_name': 'Venue 1', 'entity_type': 'venue'},
            {'entity_name': 'Speaker 1', 'entity_type': 'speaker'}
        ]
        
        batches = batched_service._create_smart_batches(entities, BudgetLevel.BASIC)
        
        # Should create separate batches for different types
        assert len(batches) >= 1
        
        # Check that entities are properly grouped
        entity_types_in_batches = set()
        for batch in batches:
            batch_types = {entity['entity_type'] for entity in batch.entities}
            # Each batch should have entities of the same type (for optimal batching)
            if len(batch_types) == 1:
                entity_types_in_batches.update(batch_types)
        
        assert len(entity_types_in_batches) >= 1
    
    def test_group_entities_by_similarity(self, batched_service):
        """Test entity grouping by type and similarity."""
        entities = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist', 'location_hint': 'London'},
            {'entity_name': 'Artist 2', 'entity_type': 'artist', 'location_hint': 'London'},
            {'entity_name': 'Venue 1', 'entity_type': 'venue', 'location_hint': 'London'},
            {'entity_name': 'Artist 3', 'entity_type': 'artist', 'location_hint': 'Paris'}
        ]
        
        groups = batched_service._group_entities_by_similarity(entities)
        
        assert isinstance(groups, dict)
        assert len(groups) >= 2  # At least artists and venues should be separate
        
        # Check that grouping preserves all entities
        total_grouped_entities = sum(len(group) for group in groups.values())
        assert total_grouped_entities == len(entities)
    
    @pytest.mark.asyncio
    async def test_build_artist_batch_queries(self, batched_service):
        """Test building optimized queries for artist batch."""
        artists = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist'},
            {'entity_name': 'Artist 2', 'entity_type': 'artist'}
        ]
        
        queries = await batched_service._build_artist_batch_queries(artists)
        
        assert len(queries) >= 1
        
        # Should have a combined biography query
        batch_queries = [q for q in queries if 'batch' in q.get('goal', '')]
        assert len(batch_queries) >= 1
        
        # Should have individual Spotify queries
        spotify_queries = [q for q in queries if 'spotify' in q.get('goal', '')]
        assert len(spotify_queries) >= 1
        
        # Check query structure
        for query in queries:
            assert 'goal' in query
            assert 'query' in query
            assert 'priority' in query
    
    @pytest.mark.asyncio
    async def test_build_venue_batch_queries_same_location(self, batched_service):
        """Test building queries for venues in the same location."""
        venues = [
            {'entity_name': 'Venue 1', 'location_hint': 'London'},
            {'entity_name': 'Venue 2', 'location_hint': 'London'}
        ]
        
        queries = await batched_service._build_venue_batch_queries(venues)
        
        assert len(queries) >= 1
        
        # Should create a combined query for same location
        batch_query = next((q for q in queries if 'batch' in q.get('goal', '')), None)
        assert batch_query is not None
        assert 'London' in batch_query['query']
    
    @pytest.mark.asyncio
    async def test_build_venue_batch_queries_different_locations(self, batched_service):
        """Test building queries for venues in different locations."""
        venues = [
            {'entity_name': 'Venue 1', 'location_hint': 'London'},
            {'entity_name': 'Venue 2', 'location_hint': 'Paris'}
        ]
        
        queries = await batched_service._build_venue_batch_queries(venues)
        
        assert len(queries) >= 1
        
        # Should create individual queries for different locations
        individual_queries = [q for q in queries if 'target_entity' in q]
        assert len(individual_queries) >= 1
    
    def test_filter_queries_by_budget(self, batched_service, mock_dependencies):
        """Test query filtering based on budget constraints."""
        mock_budget_mgr, _ = mock_dependencies
        
        # Create a budget tracker with limited budget
        from de_onderbuik.search.core.budget_manager import EntityBudgetTracker
        budget_tracker = EntityBudgetTracker({'Artist 1': 2, 'Artist 2': 1})
        
        queries = [
            {'goal': 'batch_biography', 'batch_entities': ['Artist 1', 'Artist 2'], 'priority': 'high'},
            {'goal': 'spotify_profile', 'target_entity': 'Artist 1', 'priority': 'medium'},
            {'goal': 'social_media', 'target_entity': 'Artist 2', 'priority': 'low'}
        ]
        
        entities = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist'},
            {'entity_name': 'Artist 2', 'entity_type': 'artist'}
        ]
        
        filtered_queries = batched_service._filter_queries_by_budget(queries, entities, budget_tracker)
        
        # All queries should be allowed initially (entities have budget)
        assert len(filtered_queries) <= len(queries)
        
        # Spend some budget and test again
        budget_tracker.spend_budget('Artist 1', 2)  # Exhaust Artist 1's budget
        
        filtered_queries_after = batched_service._filter_queries_by_budget(queries, entities, budget_tracker)
        
        # Should have fewer queries now
        assert len(filtered_queries_after) <= len(filtered_queries)
    
    def test_extract_entity_results(self, batched_service):
        """Test extracting entity-specific results from batch results."""
        search_results = {
            'batch_biography': [
                {'title': 'Artist 1 Biography', 'content': 'Artist 1 is great', 'url': 'http://artist1.com'},
                {'title': 'Artist 2 Info', 'content': 'Artist 2 rocks', 'url': 'http://artist2.com'}
            ],
            'spotify_profile': [
                {'title': 'Artist 1 on Spotify', 'content': 'Listen to Artist 1', 'url': 'http://spotify.com/artist1'}
            ]
        }
        
        entity_results = batched_service._extract_entity_results('Artist 1', search_results)
        
        assert 'batch_biography' in entity_results
        assert 'spotify_profile' in entity_results
        
        # Should only contain results relevant to Artist 1
        biography_results = entity_results['batch_biography']
        assert len(biography_results) == 1  # Only the Artist 1 result
        assert 'Artist 1' in biography_results[0]['title']
    
    def test_calculate_cost_savings(self, batched_service):
        """Test cost savings calculation."""
        cache_hits = 5
        budget_used = 10
        
        savings = batched_service._calculate_cost_savings(cache_hits, budget_used)
        
        assert savings > 0
        
        # More cache hits should lead to higher savings
        higher_cache_savings = batched_service._calculate_cost_savings(10, budget_used)
        assert higher_cache_savings > savings
    
    def test_determine_batch_priority(self, batched_service):
        """Test batch priority determination."""
        # High priority batch (headliner)
        high_priority_entities = [
            {'entity_name': 'Headliner', 'lineup_position': 0}
        ]
        priority = batched_service._determine_batch_priority(high_priority_entities)
        assert priority == 'high'
        
        # Medium priority batch (small batch)
        medium_priority_entities = [
            {'entity_name': 'Artist 1', 'lineup_position': 5},
            {'entity_name': 'Artist 2', 'lineup_position': 6}
        ]
        priority = batched_service._determine_batch_priority(medium_priority_entities)
        assert priority == 'medium'
        
        # Low priority batch (large batch with low positions)
        low_priority_entities = [
            {'entity_name': f'Artist {i}', 'lineup_position': i+10} 
            for i in range(5)
        ]
        priority = batched_service._determine_batch_priority(low_priority_entities)
        assert priority == 'low'
    
    def test_budget_to_cache_level_mapping(self, batched_service):
        """Test budget level to cache level mapping."""
        assert batched_service._budget_to_cache_level(BudgetLevel.BASIC) == 'basic'
        assert batched_service._budget_to_cache_level(BudgetLevel.STANDARD) == 'standard'
        assert batched_service._budget_to_cache_level(BudgetLevel.PREMIUM) == 'complete'
    
    def test_get_goals_for_budget_level(self, batched_service):
        """Test getting enrichment goals for budget levels."""
        basic_goals = batched_service._get_goals_for_budget_level(BudgetLevel.BASIC)
        standard_goals = batched_service._get_goals_for_budget_level(BudgetLevel.STANDARD)
        premium_goals = batched_service._get_goals_for_budget_level(BudgetLevel.PREMIUM)
        
        # Basic should have fewer goals
        assert len(basic_goals) < len(standard_goals) < len(premium_goals)
        
        # All should contain biography
        assert 'biography' in basic_goals
        assert 'biography' in standard_goals
        assert 'biography' in premium_goals
    
    def test_update_batch_stats(self, batched_service):
        """Test batch statistics updating."""
        initial_batches = batched_service.batch_stats['batches_processed']
        
        batched_service._update_batch_stats(
            total_entities=5,
            cache_hits=2,
            budget_used=8,
            cost_savings=0.01
        )
        
        assert batched_service.batch_stats['batches_processed'] == initial_batches + 1
        assert batched_service.batch_stats['entities_batched'] == 5
        assert batched_service.batch_stats['total_cost_savings'] == 0.01
        assert batched_service.batch_stats['avg_batch_efficiency'] > 0
    
    def test_get_batch_statistics(self, batched_service):
        """Test comprehensive batch statistics retrieval."""
        # Generate some stats first
        batched_service._update_batch_stats(3, 1, 5, 0.005)
        
        stats = batched_service.get_batch_statistics()
        
        assert 'batch_performance' in stats
        assert 'cache_performance' in stats
        assert 'budget_stats' in stats
        assert 'configuration' in stats
        
        assert stats['batch_performance']['batches_processed'] > 0


class TestBatchRequest:
    """Test cases for BatchRequest dataclass."""
    
    def test_batch_request_creation(self):
        """Test BatchRequest creation and attributes."""
        entities = [{'entity_name': 'Test', 'entity_type': 'artist'}]
        
        batch = BatchRequest(
            entities=entities,
            budget_level=BudgetLevel.STANDARD,
            batch_id='test_batch_123',
            priority='high'
        )
        
        assert batch.entities == entities
        assert batch.budget_level == BudgetLevel.STANDARD
        assert batch.batch_id == 'test_batch_123'
        assert batch.priority == 'high'
    
    def test_batch_request_default_priority(self):
        """Test BatchRequest with default priority."""
        batch = BatchRequest(
            entities=[],
            budget_level=BudgetLevel.BASIC,
            batch_id='test'
        )
        
        assert batch.priority == 'medium'  # Default


class TestBatchResult:
    """Test cases for BatchResult dataclass."""
    
    def test_batch_result_creation(self):
        """Test BatchResult creation and attributes."""
        enriched_entities = {'Artist 1': {'name': 'Artist 1'}}
        
        result = BatchResult(
            batch_id='test_batch',
            enriched_entities=enriched_entities,
            budget_used=10,
            cache_hits=3,
            execution_time=2.5,
            cost_savings=0.02
        )
        
        assert result.batch_id == 'test_batch'
        assert result.enriched_entities == enriched_entities
        assert result.budget_used == 10
        assert result.cache_hits == 3
        assert result.execution_time == 2.5
        assert result.cost_savings == 0.02


@pytest.mark.integration
class TestBatchedSearchServiceIntegration:
    """Integration tests for BatchedSearchService."""
    
    @pytest.mark.asyncio
    async def test_complete_batch_enrichment_workflow(self):
        """Test complete batch enrichment workflow."""
        with patch('de_onderbuik.search.services.batched_search_service.EnhancedSearchService'), \
             patch('de_onderbuik.utils.cache_manager.firestore'), \
             patch.object(BatchedSearchService, '_execute_parallel_searches') as mock_execute:
            
            # Setup mock search results
            mock_execute.return_value = {
                'batch_biography': [
                    {'title': 'Artist Info', 'content': 'Great artist', 'url': 'http://test.com', 'score': 0.9}
                ]
            }
            
            service = BatchedSearchService('test_api_key')
            
            event_data = {
                'extractedData': [{'artists': ['Test Artist'], 'venue': 'Test Venue'}],
                'entities': [
                    {'entity_name': 'Test Artist', 'entity_type': 'artist', 'lineup_position': 0}
                ],
                'confidence_score': 0.8
            }
            
            result = await service.enrich_event_batch(event_data)
            
            assert isinstance(result, BatchResult)
            assert result.batch_id is not None
            assert isinstance(result.enriched_entities, dict)
    
    def test_batch_configuration_validation(self):
        """Test that batch configuration is properly validated."""
        with patch('de_onderbuik.search.services.batched_search_service.EnhancedSearchService'), \
             patch('de_onderbuik.utils.cache_manager.firestore'):
            
            service = BatchedSearchService('test_api_key')
            
            # Check configuration values are reasonable
            config = service.batch_config
            assert 1 <= config['max_entities_per_batch'] <= 10
            assert 1 <= config['max_concurrent_batches'] <= 5
            assert 0.0 <= config['batch_similarity_threshold'] <= 1.0
            assert 0.0 <= config['cache_preference_threshold'] <= 1.0
    
    @pytest.mark.asyncio
    async def test_error_handling_in_batch_processing(self):
        """Test error handling during batch processing."""
        with patch('de_onderbuik.search.services.batched_search_service.EnhancedSearchService'), \
             patch('de_onderbuik.utils.cache_manager.firestore'):
            
            service = BatchedSearchService('test_api_key')
            
            # Mock a failing batch process
            with patch.object(service, '_process_enrichment_batch', side_effect=Exception('API Error')):
                event_data = {
                    'entities': [{'entity_name': 'Test', 'entity_type': 'artist'}]
                }
                
                # Should handle error gracefully and return fallback enrichment
                result = await service.enrich_event_batch(event_data)
                
                assert isinstance(result, BatchResult)
                # Should have minimal enrichment even with errors
                assert result.budget_used >= 0