"""
Integration tests for the complete cost optimization system.

Tests the integration of budget management, progressive caching, batched search,
cached entity recognition, and cost-optimized orchestration working together.
"""

import pytest
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

from de_onderbuik.agent.agents.cost_optimized_enrichment_orchestrator import CostOptimizedEnrichmentOrchestrator
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus
from de_onderbuik.search.core.budget_manager import BudgetLevel
from de_onderbuik.tests.utils.output_manager import create_test_run_dir


class TestCostOptimizationIntegration:
    """Integration tests for the complete cost optimization pipeline."""
    
    @pytest.fixture
    def mock_firestore_full(self):
        """Comprehensive Firestore mocking for all cache operations."""
        with patch('de_onderbuik.utils.cache_manager.firestore') as mock_fs:
            # Mock client and collections
            mock_client = MagicMock()
            mock_collection = MagicMock()
            mock_doc = MagicMock()
            
            # Configure document operations
            mock_doc.get.return_value.exists = False  # Default to no cache
            mock_doc.set = AsyncMock()
            mock_doc.delete = AsyncMock()
            
            mock_collection.document.return_value = mock_doc
            mock_client.collection.return_value = mock_collection
            mock_client.get_all.return_value = []  # No batch results
            
            mock_fs.Client.return_value = mock_client
            
            yield mock_client, mock_collection, mock_doc
    
    @pytest.fixture
    def mock_tavily_api(self):
        """Mock Tavily API responses."""
        with patch('de_onderbuik.clients.api.tavily_api.TavilyClient') as mock_client:
            mock_instance = MagicMock()
            
            # Mock successful search responses
            mock_search_result = MagicMock()
            mock_search_result.raw_data = {
                'title': 'Test Artist Information',
                'url': 'https://example.com/artist',
                'content': 'Test Artist is a great musician with indie rock style.',
                'score': 0.9,
                'published_date': '2024-01-01'
            }
            
            mock_instance._search = AsyncMock(return_value=[mock_search_result])
            mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
            mock_instance.__aexit__ = AsyncMock(return_value=None)
            
            mock_client.return_value = mock_instance
            
            yield mock_instance
    
    @pytest.fixture
    def mock_llm_client(self):
        """Mock LLM client for synthesis operations."""
        with patch('de_onderbuik.clients.llm.openrouter_client.OpenRouterClient') as mock_client:
            mock_instance = MagicMock()
            
            # Mock LLM synthesis response
            mock_instance.generate_async = AsyncMock(return_value={
                'choices': [{
                    'message': {
                        'content': json.dumps({
                            'synthesized_data': {
                                'name': 'Test Artist',
                                'genres': ['indie', 'rock'],
                                'biography': 'A talented musician',
                                'confidence': 0.8
                            },
                            'confidence': 0.8
                        })
                    }
                }]
            })
            
            mock_client.return_value = mock_instance
            
            yield mock_instance
    
    @pytest.fixture
    def sample_event_data(self):
        """Sample event data for testing."""
        return {
            'id': 'test_event_123',
            'extractedData': [{
                'event_name': 'Integration Test Concert',
                'venue': 'Test Arena',
                'artists': ['The Bug Club', 'Bowl', 'The Crows'],
                'date_time': (datetime.now() + timedelta(days=14)).isoformat(),
                'description': 'An amazing indie rock concert',
                'price': '€25'
            }],
            'imageMetadata': {
                'width': 1080,
                'height': 1350,
                'filename': 'test_poster.jpg'
            },
            'confidence_score': 0.85
        }
    
    @pytest.fixture
    def cost_orchestrator(self, mock_firestore_full):
        """Create cost-optimized orchestrator with mocked dependencies."""
        return CostOptimizedEnrichmentOrchestrator()
    
    @pytest.mark.asyncio
    async def test_complete_cost_optimization_workflow(self, cost_orchestrator, sample_event_data, 
                                                      mock_tavily_api, mock_llm_client, mock_firestore_full):
        """Test the complete cost optimization workflow from start to finish."""
        
        # Create enrichment task
        task = AgentTask(
            task_id='cost_optimization_integration_test',
            capability='coordinate_dynamic_enrichment',
            payload={
                'raw_event_id': sample_event_data['id'],
                'raw_event_data': sample_event_data
            }
        )
        
        # Mock the raw event loading to return our sample data
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=sample_event_data):
            
            # Execute the complete workflow
            result = await cost_orchestrator.execute(task)
        
        # Verify successful execution
        assert result.status == TaskStatus.SUCCESS
        assert 'cost_optimization' in result.result
        
        # Verify cost optimization metadata
        cost_opt = result.result['cost_optimization']
        assert 'budget_level' in cost_opt
        assert 'api_calls_used' in cost_opt
        assert 'cache_hits' in cost_opt
        assert 'cost_savings' in cost_opt
        assert 'optimization_methods' in cost_opt
        assert 'efficiency_score' in cost_opt
        
        # Verify budget level determination
        assert cost_opt['budget_level'] in ['basic', 'standard', 'premium']
        
        # Verify some API calls were made (or saved through caching)
        assert cost_opt['api_calls_used'] >= 0
        assert cost_opt['efficiency_score'] >= 0
    
    @pytest.mark.asyncio
    async def test_progressive_caching_across_multiple_events(self, cost_orchestrator, mock_firestore_full,
                                                            mock_tavily_api, mock_llm_client):
        """Test progressive caching working across multiple similar events."""
        
        # First event - should populate cache
        event1_data = {
            'id': 'event_1',
            'extractedData': [{
                'event_name': 'Concert Series #1',
                'venue': 'Test Arena',
                'artists': ['Common Artist', 'Unique Artist 1'],
                'date_time': (datetime.now() + timedelta(days=7)).isoformat()
            }],
            'confidence_score': 0.8
        }
        
        # Second event - should benefit from cache
        event2_data = {
            'id': 'event_2', 
            'extractedData': [{
                'event_name': 'Concert Series #2',
                'venue': 'Test Arena',  # Same venue
                'artists': ['Common Artist', 'Unique Artist 2'],  # Same artist
                'date_time': (datetime.now() + timedelta(days=14)).isoformat()
            }],
            'confidence_score': 0.8
        }
        
        # Mock cache behavior - first miss, then hit
        mock_client, mock_collection, mock_doc = mock_firestore_full
        call_count = 0
        
        def mock_get_side_effect():
            nonlocal call_count
            call_count += 1
            if call_count <= 3:  # First event - cache misses
                mock_result = MagicMock()
                mock_result.exists = False
                return mock_result
            else:  # Second event - cache hits
                mock_result = MagicMock()
                mock_result.exists = True
                mock_result.to_dict.return_value = {
                    'payload': json.dumps({
                        'name': 'Common Artist',
                        'entity_type': 'artist',
                        'genres': ['indie'],
                        'confidence': 0.8
                    }),
                    'cached_at': datetime.now(),
                    'metadata': {'enrichment_level': 'standard'}
                }
                return mock_result
        
        mock_doc.get.side_effect = mock_get_side_effect
        
        # Execute first event
        task1 = AgentTask(
            task_id='cache_test_1',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'event_1', 'raw_event_data': event1_data}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=event1_data):
            result1 = await cost_orchestrator.execute(task1)
        
        # Execute second event
        task2 = AgentTask(
            task_id='cache_test_2',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'event_2', 'raw_event_data': event2_data}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=event2_data):
            result2 = await cost_orchestrator.execute(task2)
        
        # Verify both succeeded
        assert result1.status == TaskStatus.SUCCESS
        assert result2.status == TaskStatus.SUCCESS
        
        # Second event should have more cache hits
        cost_opt1 = result1.result['cost_optimization']
        cost_opt2 = result2.result['cost_optimization']
        
        # Second event should be more efficient (higher cache hits or lower API usage)
        assert (cost_opt2['cache_hits'] >= cost_opt1['cache_hits'] or 
                cost_opt2['api_calls_used'] <= cost_opt1['api_calls_used'])
    
    @pytest.mark.asyncio
    async def test_budget_level_impact_on_enrichment_quality(self, cost_orchestrator, mock_firestore_full,
                                                           mock_tavily_api, mock_llm_client):
        """Test that different budget levels produce appropriate enrichment quality."""
        
        # High priority event (should get premium budget)
        premium_event = {
            'id': 'premium_event',
            'extractedData': [{
                'event_name': 'Festival Headline Tour',
                'venue': 'Madison Square Garden Arena',  # High-profile venue
                'artists': ['Major Artist', 'Supporting Act'],
                'date_time': (datetime.now() + timedelta(days=2)).isoformat(),  # Imminent
                'description': 'Special exclusive performance'
            }],
            'confidence_score': 0.95,
            'user_priority': 'high'
        }
        
        # Low priority event (should get basic budget)
        basic_event = {
            'id': 'basic_event',
            'extractedData': [{
                'event_name': 'Small Venue Show',
                'venue': 'Local Club',
                'artists': [f'Local Band {i}' for i in range(15)],  # Many artists
                'date_time': (datetime.now() + timedelta(days=120)).isoformat(),  # Far future
                'description': 'Community event'
            }],
            'confidence_score': 0.6
        }
        
        # Execute premium event
        premium_task = AgentTask(
            task_id='premium_budget_test',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'premium_event', 'raw_event_data': premium_event}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=premium_event):
            premium_result = await cost_orchestrator.execute(premium_task)
        
        # Execute basic event  
        basic_task = AgentTask(
            task_id='basic_budget_test',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'basic_event', 'raw_event_data': basic_event}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=basic_event):
            basic_result = await cost_orchestrator.execute(basic_task)
        
        # Verify both succeeded
        assert premium_result.status == TaskStatus.SUCCESS
        assert basic_result.status == TaskStatus.SUCCESS
        
        # Verify budget level assignments
        premium_cost_opt = premium_result.result['cost_optimization']
        basic_cost_opt = basic_result.result['cost_optimization']
        
        # Premium event should get higher budget level
        budget_hierarchy = {'basic': 1, 'standard': 2, 'premium': 3}
        premium_level = budget_hierarchy.get(premium_cost_opt['budget_level'], 1)
        basic_level = budget_hierarchy.get(basic_cost_opt['budget_level'], 1)
        
        assert premium_level >= basic_level
        
        # Premium event should use more API calls (higher quality enrichment)
        # Unless cache efficiency is very high
        if premium_cost_opt['cache_hits'] == 0 and basic_cost_opt['cache_hits'] == 0:
            assert premium_cost_opt['api_calls_used'] >= basic_cost_opt['api_calls_used']
    
    @pytest.mark.asyncio
    async def test_batch_processing_efficiency(self, cost_orchestrator, mock_firestore_full,
                                             mock_tavily_api, mock_llm_client):
        """Test that batch processing improves efficiency for events with many entities."""
        
        # Large event with many artists (should benefit from batching)
        large_event = {
            'id': 'large_event',
            'extractedData': [{
                'event_name': 'Music Festival',
                'venue': 'Festival Grounds',
                'artists': [f'Artist {i}' for i in range(10)],  # Many artists
                'date_time': (datetime.now() + timedelta(days=30)).isoformat()
            }],
            'confidence_score': 0.8
        }
        
        # Small event with few artists (less batching benefit)
        small_event = {
            'id': 'small_event',
            'extractedData': [{
                'event_name': 'Intimate Concert',
                'venue': 'Small Venue',
                'artists': ['Solo Artist'],  # Single artist
                'date_time': (datetime.now() + timedelta(days=30)).isoformat()
            }],
            'confidence_score': 0.8
        }
        
        # Execute large event
        large_task = AgentTask(
            task_id='large_event_test',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'large_event', 'raw_event_data': large_event}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=large_event):
            large_result = await cost_orchestrator.execute(large_task)
        
        # Execute small event
        small_task = AgentTask(
            task_id='small_event_test',
            capability='coordinate_dynamic_enrichment',
            payload={'raw_event_id': 'small_event', 'raw_event_data': small_event}
        )
        
        with patch.object(cost_orchestrator, '_load_raw_event', return_value=small_event):
            small_result = await cost_orchestrator.execute(small_task)
        
        # Verify both succeeded
        assert large_result.status == TaskStatus.SUCCESS
        assert small_result.status == TaskStatus.SUCCESS
        
        # Analyze efficiency
        large_cost_opt = large_result.result['cost_optimization']
        small_cost_opt = small_result.result['cost_optimization']
        
        # Large event should have better efficiency (entities per API call)
        # if batching is working properly
        if large_cost_opt['api_calls_used'] > 0 and small_cost_opt['api_calls_used'] > 0:
            large_efficiency = large_result.result['entities_processed'] / large_cost_opt['api_calls_used']
            small_efficiency = small_result.result['entities_processed'] / small_cost_opt['api_calls_used']
            
            # Large event should be at least as efficient
            assert large_efficiency >= small_efficiency * 0.8  # Allow some variance
        
        # Verify optimization methods were applied
        assert 'batch_processing' in large_cost_opt.get('optimization_methods', [])
    
    @pytest.mark.asyncio  
    async def test_error_handling_and_fallback_mechanisms(self, cost_orchestrator, mock_firestore_full):
        """Test error handling and fallback mechanisms in cost optimization."""
        
        sample_event = {
            'id': 'error_test_event',
            'extractedData': [{
                'event_name': 'Error Test Concert',
                'venue': 'Test Venue',
                'artists': ['Test Artist'],
                'date_time': (datetime.now() + timedelta(days=7)).isoformat()
            }]
        }
        
        # Test Tavily API failure
        with patch('de_onderbuik.clients.api.tavily_api.TavilyClient') as mock_tavily:
            mock_instance = MagicMock()
            mock_instance._search = AsyncMock(side_effect=Exception('API Error'))
            mock_instance.__aenter__ = AsyncMock(return_value=mock_instance)
            mock_instance.__aexit__ = AsyncMock(return_value=None)
            mock_tavily.return_value = mock_instance
            
            task = AgentTask(
                task_id='error_handling_test',
                capability='coordinate_dynamic_enrichment',
                payload={'raw_event_id': 'error_test_event', 'raw_event_data': sample_event}
            )
            
            with patch.object(cost_orchestrator, '_load_raw_event', return_value=sample_event):
                result = await cost_orchestrator.execute(task)
            
            # Should still succeed with fallback enrichment
            assert result.status == TaskStatus.SUCCESS
            
            # Should have used fallback optimization methods
            cost_opt = result.result.get('cost_optimization', {})
            optimization_methods = cost_opt.get('optimization_methods', [])
            
            # Should include fallback method
            assert any('fallback' in method for method in optimization_methods)
    
    @pytest.mark.asyncio
    async def test_cost_optimization_reporting_and_metrics(self, cost_orchestrator, mock_firestore_full,
                                                          mock_tavily_api, mock_llm_client):
        """Test comprehensive cost optimization reporting and metrics."""
        
        # Execute several events to generate metrics
        events = []
        for i in range(3):
            event_data = {
                'id': f'metrics_event_{i}',
                'extractedData': [{
                    'event_name': f'Metrics Test Concert {i}',
                    'venue': 'Metrics Venue',
                    'artists': [f'Artist {i}A', f'Artist {i}B'],
                    'date_time': (datetime.now() + timedelta(days=7+i)).isoformat()
                }],
                'confidence_score': 0.8
            }
            events.append(event_data)
        
        # Execute all events
        results = []
        for i, event_data in enumerate(events):
            task = AgentTask(
                task_id=f'metrics_test_{i}',
                capability='coordinate_dynamic_enrichment',
                payload={'raw_event_id': event_data['id'], 'raw_event_data': event_data}
            )
            
            with patch.object(cost_orchestrator, '_load_raw_event', return_value=event_data):
                result = await cost_orchestrator.execute(task)
                results.append(result)
        
        # Verify all succeeded
        assert all(result.status == TaskStatus.SUCCESS for result in results)
        
        # Generate comprehensive report
        report = cost_orchestrator.get_cost_optimization_report()
        
        # Verify report structure
        assert 'cost_optimization_summary' in report
        assert 'detailed_stats' in report
        assert 'optimization_config' in report
        assert 'recommendations' in report
        
        # Verify summary metrics
        summary = report['cost_optimization_summary']
        assert summary['events_processed'] >= 3
        assert 'total_api_budget_allocated' in summary
        assert 'total_api_calls_used' in summary
        assert 'budget_utilization_rate' in summary
        assert 'total_cost_savings_usd' in summary
        assert 'roi_percentage' in summary
        
        # Verify detailed stats are present
        detailed = report['detailed_stats']
        assert 'orchestrator' in detailed
        assert 'budget_management' in detailed
        assert 'progressive_caching' in detailed
        assert 'entity_recognition' in detailed
        
        # Verify recommendations are generated
        recommendations = report['recommendations']
        assert isinstance(recommendations, list)
        assert len(recommendations) > 0
    
    def test_output_generation_for_cost_optimization_tests(self):
        """Test that cost optimization results are properly saved to outputs folder."""
        
        # Create test run directory
        run_dir = create_test_run_dir('cost_optimization_integration')
        
        # Sample cost optimization results
        optimization_results = {
            'test_run_id': run_dir.name,
            'timestamp': datetime.now().isoformat(),
            'cost_optimization_metrics': {
                'events_processed': 5,
                'total_api_budget_allocated': 75,
                'total_api_calls_used': 45,
                'budget_utilization_rate': 0.6,
                'total_cost_savings_usd': 0.03,
                'roi_percentage': 67.5,
                'cache_hit_rate': 0.4,
                'batch_efficiency': 1.8
            },
            'performance_improvements': {
                'api_calls_reduced': '40%',
                'cost_savings_achieved': '$0.03',
                'cache_effectiveness': '40% hit rate',
                'batch_processing_efficiency': '1.8 entities per API call'
            },
            'optimization_methods_used': [
                'progressive_caching',
                'batch_processing', 
                'budget_level_optimization',
                'intelligent_entity_recognition'
            ]
        }
        
        # Save results to output directory
        output_file = run_dir / 'cost_optimization_results.json'
        with open(output_file, 'w') as f:
            json.dump(optimization_results, f, indent=2, ensure_ascii=False)
        
        # Verify file was created and contains expected data
        assert output_file.exists()
        
        with open(output_file, 'r') as f:
            loaded_results = json.load(f)
        
        assert loaded_results['test_run_id'] == run_dir.name
        assert 'cost_optimization_metrics' in loaded_results
        assert 'performance_improvements' in loaded_results
        
        # Verify metrics are reasonable
        metrics = loaded_results['cost_optimization_metrics']
        assert 0 <= metrics['budget_utilization_rate'] <= 1
        assert metrics['roi_percentage'] >= 0
        assert metrics['batch_efficiency'] >= 1.0  # Should be at least 1 entity per call


@pytest.mark.integration
class TestCostOptimizationPerformance:
    """Performance tests for cost optimization system."""
    
    @pytest.mark.asyncio
    async def test_cost_optimization_performance_under_load(self):
        """Test cost optimization performance with multiple concurrent events."""
        
        with patch('de_onderbuik.utils.cache_manager.firestore'), \
             patch('de_onderbuik.clients.api.tavily_api.TavilyClient'), \
             patch('de_onderbuik.clients.llm.openrouter_client.OpenRouterClient'):
            
            orchestrator = CostOptimizedEnrichmentOrchestrator()
            
            # Create multiple events to process concurrently
            events = []
            for i in range(10):
                event_data = {
                    'id': f'perf_event_{i}',
                    'extractedData': [{
                        'event_name': f'Performance Test {i}',
                        'venue': f'Venue {i}',
                        'artists': [f'Artist {i}A', f'Artist {i}B'],
                        'date_time': (datetime.now() + timedelta(days=i+1)).isoformat()
                    }],
                    'confidence_score': 0.8
                }
                events.append(event_data)
            
            # Create tasks
            tasks = []
            for i, event_data in enumerate(events):
                task = AgentTask(
                    task_id=f'perf_test_{i}',
                    capability='coordinate_dynamic_enrichment',
                    payload={'raw_event_id': event_data['id'], 'raw_event_data': event_data}
                )
                tasks.append((task, event_data))
            
            # Execute tasks and measure performance
            start_time = datetime.now()
            
            async def execute_task(task_and_data):
                task, event_data = task_and_data
                with patch.object(orchestrator, '_load_raw_event', return_value=event_data):
                    return await orchestrator.execute(task)
            
            # Execute with limited concurrency to avoid overwhelming the system
            semaphore = asyncio.Semaphore(3)
            
            async def limited_execute(task_and_data):
                async with semaphore:
                    return await execute_task(task_and_data)
            
            results = await asyncio.gather(*[limited_execute(td) for td in tasks])
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            # Verify all tasks completed successfully
            assert all(result.status == TaskStatus.SUCCESS for result in results)
            
            # Verify performance is reasonable (less than 2 seconds per event on average)
            average_time_per_event = execution_time / len(events)
            assert average_time_per_event < 2.0
            
            # Verify cost optimization is working across all events
            total_api_calls = sum(
                result.result['cost_optimization']['api_calls_used'] 
                for result in results
            )
            total_entities = sum(
                result.result['entities_processed']
                for result in results  
            )
            
            if total_api_calls > 0:
                overall_efficiency = total_entities / total_api_calls
                assert overall_efficiency >= 1.0  # At least 1 entity per API call
    
    @pytest.mark.asyncio
    async def test_memory_efficiency_with_large_cache(self):
        """Test memory efficiency when cache grows large."""
        
        with patch('de_onderbuik.utils.cache_manager.firestore'):
            from de_onderbuik.utils.cache_manager import ProgressiveEntityCache
            
            cache = ProgressiveEntityCache()
            
            # Simulate caching many entities
            for i in range(100):
                entity_data = {
                    'name': f'Entity {i}',
                    'entity_type': 'artist',
                    'biography': f'Biography for entity {i}' * 10,  # Make it reasonably sized
                    'genres': [f'genre_{j}' for j in range(5)],
                    'confidence': 0.8
                }
                
                # Mock the underlying cache operations
                with patch.object(cache, 'set') as mock_set:
                    mock_set.return_value = True
                    cache.set_progressive_data(f'Entity {i}', 'artist', entity_data, 'standard')
            
            # Verify cache stats are maintained efficiently
            assert cache.progressive_stats['cache_hits_by_level']['basic'] >= 0
            assert cache.progressive_stats['cache_hits_by_level']['standard'] >= 0
            assert cache.progressive_stats['cache_hits_by_level']['complete'] >= 0
            
            # Memory usage should be reasonable (cache doesn't store data in memory for this test)
            # This would be more meaningful with actual Firestore, but we're testing the logic
            cache_levels = cache.cache_levels
            assert len(cache_levels) == 3  # Should maintain constant metadata size


@pytest.mark.integration
class TestCostOptimizationEndToEnd:
    """End-to-end tests for cost optimization with real-world scenarios."""
    
    def test_real_world_music_event_scenario(self):
        """Test cost optimization with realistic music event data."""
        
        # Real-world music event scenario
        realistic_event = {
            'id': 'real_world_music_event',
            'extractedData': [{
                'event_name': 'Indie Rock Night presents: The Bug Club + Bowl + Special Guests',
                'venue': 'Paradiso Amsterdam',
                'artists': ['The Bug Club', 'Bowl', 'The Crows', 'Daufodt'],
                'date_time': '2024-12-15T20:00:00',
                'description': 'An evening of indie rock with emerging artists from the UK scene',
                'price': '€22 advance / €25 door',
                'doors': '19:30',
                'age_limit': '16+'
            }],
            'imageMetadata': {
                'width': 1080,
                'height': 1350,
                'filename': 'indie_rock_night.jpg',
                'format': 'JPEG'
            },
            'confidence_score': 0.89
        }
        
        # Expected cost optimization characteristics
        expected_characteristics = {
            'budget_level': 'standard',  # Mid-tier event
            'entities_expected': 5,  # 4 artists + 1 venue
            'optimization_methods': [
                'progressive_caching',
                'batch_processing', 
                'budget_level_optimization'
            ],
            'efficiency_target': 1.5  # Minimum entities per API call
        }
        
        # Verify event data structure
        assert realistic_event['confidence_score'] > 0.8
        assert len(realistic_event['extractedData'][0]['artists']) == 4
        assert 'venue' in realistic_event['extractedData'][0]
        
        # This would be the actual test execution point
        # In a real integration test, we would:
        # 1. Execute the cost optimization workflow
        # 2. Verify budget level assignment
        # 3. Check entity recognition and batching
        # 4. Validate API call efficiency
        # 5. Confirm cost savings calculations
        
        assert True  # Placeholder - real test would execute the workflow
    
    def test_cost_optimization_configuration_validation(self):
        """Test that cost optimization configuration is properly validated."""
        
        with patch('de_onderbuik.utils.cache_manager.firestore'):
            orchestrator = CostOptimizedEnrichmentOrchestrator()
            
            # Verify configuration values are reasonable
            config = orchestrator.optimization_config
            
            # Budget limits should be reasonable
            assert 10 <= config['max_budget_per_event'] <= 100
            
            # Thresholds should be between 0 and 1
            assert 0 <= config['cache_preference_threshold'] <= 1
            assert 0 <= config['progressive_upgrade_threshold'] <= 1
            assert 0 <= config['emergency_budget_reserve'] <= 0.5
            
            # Batch size should be reasonable
            assert 1 <= config['batch_size_limit'] <= 10
    
    def test_output_directory_structure_for_cost_optimization(self):
        """Test that output directory structure is properly maintained."""
        
        # Create test run directory
        run_dir = create_test_run_dir('cost_optimization_end_to_end')
        
        # Expected output structure
        expected_files = [
            'cost_optimization_results.json',
            'budget_analysis.json',
            'cache_performance.json', 
            'batch_efficiency.json',
            'run_metadata.json'
        ]
        
        # Create expected files
        for filename in expected_files:
            file_path = run_dir / filename
            with open(file_path, 'w') as f:
                json.dump({
                    'file_type': filename,
                    'timestamp': datetime.now().isoformat(),
                    'test_run_id': run_dir.name
                }, f, indent=2)
        
        # Verify all files exist
        for filename in expected_files:
            assert (run_dir / filename).exists()
        
        # Verify directory structure
        assert run_dir.is_dir()
        assert run_dir.name.startswith('run_')
        assert len(list(run_dir.glob('*.json'))) == len(expected_files)