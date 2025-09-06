"""
Integration tests for Preference Learning Flow

Tests the complete preference learning pipeline:
    - End-to-end learning from interactions to personalization
    - Integration between implicit and explicit learning
    - Personalization application to real scenarios
    - Preference persistence and retrieval
    - Privacy controls and data management
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock
import asyncio

from de_onderbuik_v4.core.learning import (
    PreferenceLearner,
    ImplicitLearner,
    ExplicitLearner,
    PersonalizationEngine,
    PreferenceAnalytics,
    PersonalizationContext,
    PersonalizationStrategy
)
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.collections.users_collection import UsersCollection
from de_onderbuik_v4.core.collections.analytics_collection import AnalyticsCollection


@pytest.fixture
def mock_db_manager():
    """Create mock ChromaDB manager."""
    manager = Mock(spec=ChromaDBManager)
    return manager


@pytest.fixture
def mock_users_collection():
    """Create mock users collection."""
    collection = Mock(spec=UsersCollection)
    collection.initialize = AsyncMock()
    collection.update_preferences = AsyncMock(return_value=True)
    collection.get_user = AsyncMock(return_value=Mock(id="test_user"))
    return collection


@pytest.fixture
def mock_analytics_collection():
    """Create mock analytics collection."""
    collection = Mock(spec=AnalyticsCollection)
    collection.initialize = AsyncMock()
    collection.track_event = AsyncMock()
    return collection


@pytest.fixture
async def learning_system(mock_db_manager, mock_users_collection, mock_analytics_collection):
    """Create complete learning system with mocked dependencies."""
    # Create main components
    preference_learner = PreferenceLearner(mock_db_manager)
    preference_learner.users = mock_users_collection
    
    implicit_learner = ImplicitLearner(mock_db_manager)
    implicit_learner.analytics = mock_analytics_collection
    
    explicit_learner = ExplicitLearner(mock_db_manager)
    explicit_learner.users = mock_users_collection
    
    personalization_engine = PersonalizationEngine(preference_learner)
    
    analytics = PreferenceAnalytics(mock_db_manager)
    analytics.analytics = mock_analytics_collection
    
    # Initialize all components
    await preference_learner.initialize()
    await implicit_learner.initialize()
    await explicit_learner.initialize()
    await personalization_engine.initialize()
    await analytics.initialize()
    
    return {
        'preference_learner': preference_learner,
        'implicit_learner': implicit_learner,
        'explicit_learner': explicit_learner,
        'personalization_engine': personalization_engine,
        'analytics': analytics
    }


@pytest.fixture
def sample_user_journey():
    """Create sample user journey data."""
    return {
        'user_id': 'journey_user_123',
        'interactions': [
            # Initial search
            {'type': 'search_query', 'data': {'query': 'jazz concerts Amsterdam'}},
            
            # Click on jazz event
            {'type': 'event_click', 'data': {'event_id': 'evt_jazz_1', 'categories': ['jazz'], 'location': 'Amsterdam', 'dwell_time': 45}},
            
            # Save the event
            {'type': 'event_save', 'data': {'event_id': 'evt_jazz_1', 'categories': ['jazz'], 'location': 'Amsterdam'}},
            
            # Search for more events
            {'type': 'search_query', 'data': {'query': 'music events tonight'}},
            
            # Click on another jazz event
            {'type': 'event_click', 'data': {'event_id': 'evt_jazz_2', 'categories': ['jazz'], 'location': 'Amsterdam', 'dwell_time': 60}},
            
            # Bounce from rock event
            {'type': 'bounce', 'data': {'event_id': 'evt_rock_1', 'categories': ['rock'], 'dwell_time': 3}},
            
            # Filter by location
            {'type': 'filter_selection', 'data': {'location': 'Amsterdam'}},
            
            # Venue interest
            {'type': 'venue_interest', 'data': {'venue_name': 'Concertgebouw', 'location': 'Amsterdam'}}
        ],
        'statements': [
            "I love jazz music",
            "I prefer events in Amsterdam",
            "I don't really like rock concerts"
        ]
    }


class TestEndToEndLearningFlow:
    """Test complete learning flow from interactions to personalization."""
    
    async def test_complete_user_journey(self, learning_system, sample_user_journey):
        """Test complete user journey through the learning system."""
        learner = learning_system['preference_learner']
        personalization = learning_system['personalization_engine']
        user_id = sample_user_journey['user_id']
        
        # Step 1: Process user interactions
        for interaction in sample_user_journey['interactions']:
            await learner.learn_from_interaction(
                user_id=user_id,
                interaction_type=interaction['type'],
                data=interaction['data']
            )
        
        # Step 2: Process explicit statements
        for statement in sample_user_journey['statements']:
            await learner.learn_from_statement(
                user_id=user_id,
                statement=statement,
                context={'source': 'conversation'}
            )
        
        # Step 3: Retrieve learned preferences
        preferences = await learner.get_preferences(user_id)
        
        # Verify preferences were learned
        assert len(preferences) > 0
        
        # Should have jazz preference (positive)
        jazz_prefs = [p for p in preferences.values() if 'jazz' in p.value.lower()]
        assert len(jazz_prefs) > 0
        assert any(p.confidence > 0.5 for p in jazz_prefs)
        
        # Should have Amsterdam location preference
        amsterdam_prefs = [p for p in preferences.values() if 'amsterdam' in p.value.lower()]
        assert len(amsterdam_prefs) > 0
        
        # Step 4: Test personalization application
        # Create mock events for personalization
        mock_events = [
            Mock(id='evt_1', title='Jazz Concert', categories=['jazz'], location='Amsterdam', popularity_score=0.7),
            Mock(id='evt_2', title='Rock Festival', categories=['rock'], location='Rotterdam', popularity_score=0.8),
            Mock(id='evt_3', title='Classical Music', categories=['classical'], location='Amsterdam', popularity_score=0.6)
        ]
        
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.BALANCED)
        
        personalized_results, explanation = await personalization.personalize_search_results(
            user_id, mock_events, context
        )
        
        # Verify personalization was applied
        assert len(personalized_results) == len(mock_events)
        assert explanation.personalized_items > 0
        assert len(explanation.preferences_used) > 0
        
        # Jazz event should be boosted
        jazz_event = next(e for e in personalized_results if 'jazz' in e.title.lower())
        assert hasattr(jazz_event, '_personalized_score')
        assert jazz_event._personalized_score > jazz_event.popularity_score
    
    async def test_batch_learning_performance(self, learning_system, sample_user_journey):
        """Test batch learning performance and efficiency."""
        learner = learning_system['preference_learner']
        user_id = sample_user_journey['user_id']
        
        # Measure batch learning time
        start_time = datetime.now()
        
        results = await learner.batch_learn(user_id, sample_user_journey['interactions'])
        
        end_time = datetime.now()
        processing_time = (end_time - start_time).total_seconds()
        
        # Verify results
        assert results['processed'] == len(sample_user_journey['interactions'])
        assert results['failed'] == 0
        assert len(results['signal_ids']) == len(sample_user_journey['interactions'])
        
        # Performance check - should process quickly
        assert processing_time < 1.0  # Less than 1 second for 8 interactions
    
    async def test_preference_evolution_over_time(self, learning_system):
        """Test how preferences evolve with more interactions."""
        learner = learning_system['preference_learner']
        user_id = 'evolution_user'
        
        # Initial weak preference for jazz
        await learner.learn_from_interaction(
            user_id=user_id,
            interaction_type='event_click',
            data={'event_id': 'evt_1', 'categories': ['jazz'], 'dwell_time': 20}
        )
        
        initial_preferences = await learner.get_preferences(user_id)
        initial_jazz_confidence = 0.0
        
        for pref in initial_preferences.values():
            if 'jazz' in pref.value.lower():
                initial_jazz_confidence = pref.confidence
                break
        
        # Add more strong jazz interactions
        for i in range(5):
            await learner.learn_from_interaction(
                user_id=user_id,
                interaction_type='event_save',
                data={'event_id': f'evt_jazz_{i}', 'categories': ['jazz'], 'dwell_time': 60}
            )
        
        # Add explicit statement
        await learner.learn_from_statement(
            user_id=user_id,
            statement="I absolutely love jazz concerts"
        )
        
        final_preferences = await learner.get_preferences(user_id)
        final_jazz_confidence = 0.0
        
        for pref in final_preferences.values():
            if 'jazz' in pref.value.lower():
                final_jazz_confidence = pref.confidence
                break
        
        # Confidence should have increased significantly
        assert final_jazz_confidence > initial_jazz_confidence
        assert final_jazz_confidence > 0.7  # Should be high confidence now


class TestImplicitExplicitIntegration:
    """Test integration between implicit and explicit learning."""
    
    async def test_implicit_explicit_reinforcement(self, learning_system):
        """Test how implicit and explicit learning reinforce each other."""
        learner = learning_system['preference_learner']
        user_id = 'reinforcement_user'
        
        # Start with implicit learning (clicks on jazz events)
        for i in range(3):
            await learner.learn_from_interaction(
                user_id=user_id,
                interaction_type='event_click',
                data={'event_id': f'evt_jazz_{i}', 'categories': ['jazz']}
            )
        
        preferences_after_implicit = await learner.get_preferences(user_id)
        implicit_confidence = 0.0
        
        for pref in preferences_after_implicit.values():
            if 'jazz' in pref.value.lower():
                implicit_confidence = pref.confidence
                break
        
        # Add explicit confirmation
        await learner.learn_from_statement(
            user_id=user_id,
            statement="I love jazz music"
        )
        
        preferences_after_explicit = await learner.get_preferences(user_id)
        combined_confidence = 0.0
        
        for pref in preferences_after_explicit.values():
            if 'jazz' in pref.value.lower():
                combined_confidence = pref.confidence
                break
        
        # Combined confidence should be higher than implicit alone
        assert combined_confidence > implicit_confidence
    
    async def test_conflicting_signals_resolution(self, learning_system):
        """Test resolution of conflicting implicit and explicit signals."""
        learner = learning_system['preference_learner']
        user_id = 'conflict_user'
        
        # Implicit behavior suggests liking rock (multiple clicks)
        for i in range(4):
            await learner.learn_from_interaction(
                user_id=user_id,
                interaction_type='event_click',
                data={'event_id': f'evt_rock_{i}', 'categories': ['rock'], 'dwell_time': 30}
            )
        
        # Explicit statement says they don't like rock
        await learner.learn_from_statement(
            user_id=user_id,
            statement="I don't like rock music"
        )
        
        preferences = await learner.get_preferences(user_id)
        
        # Should handle the conflict - explicit statement should have higher weight
        rock_prefs = [p for p in preferences.values() if 'rock' in p.value.lower()]
        
        if rock_prefs:
            # If there's a rock preference, it should be negative or low confidence
            rock_pref = rock_prefs[0]
            assert rock_pref.preference_type.value == 'negative' or rock_pref.confidence < 0.5


class TestPersonalizationApplication:
    """Test application of learned preferences to personalization."""
    
    async def test_search_personalization_effectiveness(self, learning_system):
        """Test effectiveness of search result personalization."""
        learner = learning_system['preference_learner']
        personalization = learning_system['personalization_engine']
        user_id = 'search_user'
        
        # Build strong jazz preference
        await learner.learn_from_statement(user_id=user_id, statement="I love jazz concerts")
        
        for i in range(5):
            await learner.learn_from_interaction(
                user_id=user_id,
                interaction_type='event_save',
                data={'event_id': f'evt_jazz_{i}', 'categories': ['jazz']}
            )
        
        # Create diverse events for personalization test
        events = [
            Mock(id='evt_jazz', title='Jazz Night', categories=['jazz'], location='Amsterdam', popularity_score=0.6),
            Mock(id='evt_rock', title='Rock Concert', categories=['rock'], location='Amsterdam', popularity_score=0.8),
            Mock(id='evt_classical', title='Orchestra', categories=['classical'], location='Amsterdam', popularity_score=0.7)
        ]
        
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.BALANCED)
        
        # Test personalization
        personalized_results, explanation = await personalization.personalize_search_results(
            user_id, events, context
        )
        
        # Jazz event should be ranked higher despite lower original popularity
        jazz_event = next(e for e in personalized_results if 'jazz' in e.title.lower())
        rock_event = next(e for e in personalized_results if 'rock' in e.title.lower())
        
        # Find their positions in the results
        jazz_position = personalized_results.index(jazz_event)
        rock_position = personalized_results.index(rock_event)
        
        # Jazz should be ranked higher (lower index) despite lower original popularity
        assert jazz_position < rock_position
        
        # Verify explanation includes jazz preference
        jazz_mentioned = any('jazz' in pref.get('value', '').lower() for pref in explanation.preferences_used)
        assert jazz_mentioned
    
    async def test_recommendation_generation_quality(self, learning_system):
        """Test quality of generated recommendations."""
        learner = learning_system['preference_learner']
        personalization = learning_system['personalization_engine']
        user_id = 'recommendation_user'
        
        # Build preferences for jazz and Amsterdam
        await learner.learn_from_statement(user_id=user_id, statement="I prefer jazz events in Amsterdam")
        
        # Create candidate events
        candidates = [
            Mock(id='evt_1', title='Jazz in Amsterdam', categories=['jazz'], location='Amsterdam', popularity_score=0.5),
            Mock(id='evt_2', title='Rock in Amsterdam', categories=['rock'], location='Amsterdam', popularity_score=0.7),
            Mock(id='evt_3', title='Jazz in Rotterdam', categories=['jazz'], location='Rotterdam', popularity_score=0.6),
            Mock(id='evt_4', title='Classical in Amsterdam', categories=['classical'], location='Amsterdam', popularity_score=0.8),
            Mock(id='evt_5', title='Pop in Berlin', categories=['pop'], location='Berlin', popularity_score=0.9)
        ]
        
        context = PersonalizationContext(user_id=user_id)
        
        recommendations, explanation = await personalization.generate_recommendations(
            user_id, candidates, context, max_recommendations=3
        )
        
        # Should prioritize jazz events in Amsterdam
        recommended_titles = [r.title for r in recommendations]
        
        # Top recommendation should ideally be jazz in Amsterdam (matches both preferences)
        top_recommendation = recommendations[0] if recommendations else None
        assert top_recommendation is not None
        
        # Should prefer events that match user preferences
        jazz_recommendations = [r for r in recommendations if 'jazz' in r.title.lower()]
        amsterdam_recommendations = [r for r in recommendations if 'amsterdam' in r.title.lower()]
        
        assert len(jazz_recommendations) > 0  # Should include jazz events
        assert len(amsterdam_recommendations) > 0  # Should include Amsterdam events


class TestPreferencePersistence:
    """Test preference persistence and data management."""
    
    async def test_preference_decay_over_time(self, learning_system):
        """Test preference decay functionality."""
        learner = learning_system['preference_learner']
        user_id = 'decay_user'
        
        # Create preference with specific timestamp
        await learner.learn_from_interaction(
            user_id=user_id,
            interaction_type='event_save',
            data={'event_id': 'evt_1', 'categories': ['jazz']}
        )
        
        preferences_before = await learner.get_preferences(user_id)
        initial_confidence = 0.0
        
        for pref in preferences_before.values():
            if 'jazz' in pref.value.lower():
                initial_confidence = pref.confidence
                # Simulate old preference by modifying timestamp
                pref.last_signal = datetime.now() - timedelta(days=60)
                break
        
        # Apply decay
        decayed_count = await learner.decay_preferences(user_id)
        
        preferences_after = await learner.get_preferences(user_id)
        final_confidence = 0.0
        
        for pref in preferences_after.values():
            if 'jazz' in pref.value.lower():
                final_confidence = pref.confidence
                break
        
        assert decayed_count > 0
        assert final_confidence < initial_confidence  # Should be decayed
    
    async def test_preference_reset_functionality(self, learning_system):
        """Test preference reset and privacy controls."""
        learner = learning_system['preference_learner']
        user_id = 'reset_user'
        
        # Build some preferences
        await learner.learn_from_statement(user_id=user_id, statement="I love jazz and classical music")
        
        preferences_before = await learner.get_preferences(user_id)
        assert len(preferences_before) > 0
        
        # Reset all preferences
        success = await learner.reset_preferences(user_id)
        
        assert success is True
        
        preferences_after = await learner.get_preferences(user_id)
        assert len(preferences_after) == 0
    
    async def test_category_specific_reset(self, learning_system):
        """Test resetting preferences for specific categories."""
        learner = learning_system['preference_learner']
        user_id = 'category_reset_user'
        
        # Build preferences in different categories
        await learner.learn_from_statement(user_id=user_id, statement="I love jazz concerts in Amsterdam")
        
        preferences_before = await learner.get_preferences(user_id)
        genre_prefs_before = [p for p in preferences_before.values() if p.category == 'genre']
        location_prefs_before = [p for p in preferences_before.values() if p.category == 'location']
        
        # Reset only genre preferences
        success = await learner.reset_preferences(user_id, category='genre')
        
        assert success is True
        
        preferences_after = await learner.get_preferences(user_id)
        genre_prefs_after = [p for p in preferences_after.values() if p.category == 'genre']
        location_prefs_after = [p for p in preferences_after.values() if p.category == 'location']
        
        # Genre preferences should be removed, location should remain
        assert len(genre_prefs_after) < len(genre_prefs_before)
        # Note: Location prefs might still exist depending on implementation


class TestAnalyticsIntegration:
    """Test integration with analytics and monitoring."""
    
    async def test_learning_event_tracking(self, learning_system):
        """Test that learning events are properly tracked for analytics."""
        analytics = learning_system['analytics']
        user_id = 'analytics_user'
        
        # Track a learning event
        event_id = await analytics.track_learning_event(
            user_id=user_id,
            event_type='preference_learned',
            data={'category': 'genre', 'value': 'jazz', 'confidence': 0.8},
            metadata={'source': 'implicit_learning'}
        )
        
        assert event_id is not None
        assert event_id.startswith('learn_evt_')
        
        # Verify event was cached
        assert len(analytics.events_cache) > 0
        cached_event = analytics.events_cache[-1]
        assert cached_event['user_id'] == user_id
        assert cached_event['event_type'] == 'preference_learned'
    
    async def test_personalization_impact_analysis(self, learning_system):
        """Test personalization impact analysis."""
        analytics = learning_system['analytics']
        
        # Simulate some personalization events
        for i in range(5):
            await analytics.track_learning_event(
                user_id=f'user_{i}',
                event_type='personalization_applied',
                data={'category': 'genre', 'boost_applied': 0.3}
            )
        
        # Analyze impact
        impact = await analytics.analyze_personalization_impact(time_period_days=1)
        
        assert impact['total_personalizations'] > 0
        assert impact['unique_users'] > 0
        assert impact['avg_personalizations_per_user'] > 0


class TestErrorHandlingAndEdgeCases:
    """Test error handling and edge cases."""
    
    async def test_learning_with_invalid_data(self, learning_system):
        """Test learning system handles invalid data gracefully."""
        learner = learning_system['preference_learner']
        user_id = 'invalid_data_user'
        
        # Test with empty data
        signal_id = await learner.learn_from_interaction(
            user_id=user_id,
            interaction_type='event_click',
            data={}
        )
        
        assert signal_id is not None  # Should handle gracefully
        
        # Test with None data
        signal_id2 = await learner.learn_from_interaction(
            user_id=user_id,
            interaction_type='event_click',
            data={'event_id': None, 'categories': None}
        )
        
        assert signal_id2 is not None  # Should handle gracefully
    
    async def test_personalization_with_no_events(self, learning_system):
        """Test personalization with empty event list."""
        personalization = learning_system['personalization_engine']
        user_id = 'no_events_user'
        
        context = PersonalizationContext(user_id=user_id)
        
        results, explanation = await personalization.personalize_search_results(
            user_id, [], context
        )
        
        assert len(results) == 0
        assert explanation.total_items == 0
        assert explanation.personalized_items == 0
    
    async def test_concurrent_learning_operations(self, learning_system):
        """Test concurrent learning operations don't interfere."""
        learner = learning_system['preference_learner']
        user_id = 'concurrent_user'
        
        # Create multiple concurrent learning tasks
        tasks = []
        for i in range(10):
            task = learner.learn_from_interaction(
                user_id=user_id,
                interaction_type='event_click',
                data={'event_id': f'evt_{i}', 'categories': ['jazz']}
            )
            tasks.append(task)
        
        # Execute concurrently
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All should succeed
        assert len(results) == 10
        assert all(isinstance(r, str) for r in results)  # All should return signal IDs
        
        # Check that all signals were recorded
        assert len(learner.signals_cache[user_id]) == 10
