"""
Tests for PreferenceLearner - Main preference learning orchestrator

Tests cover:
    - Interaction processing and learning
    - Batch learning operations
    - Preference retrieval and filtering
    - Confidence calculation
    - Time decay functionality
    - Preference reset operations
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
import uuid

from de_onderbuik_v4.core.learning.preference_learner import (
    PreferenceLearner,
    LearnedPreference,
    InteractionSignal,
    PreferenceType,
    LearningSource,
    LEARNING_CONFIG
)
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.collections.users_collection import UsersCollection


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
    return collection


@pytest.fixture
async def preference_learner(mock_db_manager, mock_users_collection):
    """Create preference learner with mocked dependencies."""
    learner = PreferenceLearner(mock_db_manager)
    learner.users = mock_users_collection
    await learner.initialize()
    return learner


class TestPreferenceLearnerInitialization:
    """Test preference learner initialization."""
    
    async def test_initialize_success(self, mock_db_manager, mock_users_collection):
        """Test successful initialization."""
        learner = PreferenceLearner(mock_db_manager)
        learner.users = mock_users_collection
        
        await learner.initialize()
        
        assert learner.initialized is True
        mock_users_collection.initialize.assert_called_once()
    
    async def test_initialize_idempotent(self, preference_learner):
        """Test initialization is idempotent."""
        # Already initialized in fixture
        users_collection = preference_learner.users
        
        await preference_learner.initialize()
        
        # Should not call initialize again
        assert users_collection.initialize.call_count == 1


class TestInteractionLearning:
    """Test learning from individual interactions."""
    
    async def test_learn_from_interaction_success(self, preference_learner):
        """Test successful interaction learning."""
        user_id = "test_user_123"
        interaction_data = {
            "event_id": "evt_456",
            "categories": ["jazz", "music"],
            "dwell_time": 45
        }
        
        signal_id = await preference_learner.learn_from_interaction(
            user_id=user_id,
            interaction_type="event_click",
            data=interaction_data
        )
        
        assert signal_id.startswith("sig_")
        assert user_id in preference_learner.signals_cache
        assert len(preference_learner.signals_cache[user_id]) == 1
        
        signal = preference_learner.signals_cache[user_id][0]
        assert signal.user_id == user_id
        assert signal.interaction_type == "event_click"
        assert signal.data == interaction_data
    
    async def test_learn_from_interaction_weight_calculation(self, preference_learner):
        """Test interaction weight calculation."""
        user_id = "test_user_123"
        
        # High-weight interaction
        await preference_learner.learn_from_interaction(
            user_id=user_id,
            interaction_type="event_save",
            data={"event_id": "evt_1"}
        )
        
        # Low-weight interaction
        await preference_learner.learn_from_interaction(
            user_id=user_id,
            interaction_type="bounce",
            data={"event_id": "evt_2"}
        )
        
        signals = preference_learner.signals_cache[user_id]
        save_signal = next(s for s in signals if s.interaction_type == "event_save")
        bounce_signal = next(s for s in signals if s.interaction_type == "bounce")
        
        assert save_signal.weight > 0.5  # Positive weight
        assert bounce_signal.weight < 0  # Negative weight
    
    async def test_learn_from_interaction_cache_limit(self, preference_learner):
        """Test signal cache size limiting."""
        user_id = "test_user_123"
        
        # Add signals beyond cache limit
        for i in range(1200):  # Exceeds 1000 limit
            await preference_learner.learn_from_interaction(
                user_id=user_id,
                interaction_type="event_click",
                data={"event_id": f"evt_{i}"}
            )
        
        # Should be limited to 500 (half of limit)
        assert len(preference_learner.signals_cache[user_id]) == 500
    
    async def test_learn_from_interaction_invalid_data(self, preference_learner):
        """Test handling of invalid interaction data."""
        user_id = "test_user_123"
        
        # Should handle empty data gracefully
        signal_id = await preference_learner.learn_from_interaction(
            user_id=user_id,
            interaction_type="event_click",
            data={}
        )
        
        assert signal_id is not None
        assert len(preference_learner.signals_cache[user_id]) == 1


class TestExplicitLearning:
    """Test learning from explicit statements."""
    
    async def test_learn_from_statement_success(self, preference_learner):
        """Test successful statement learning."""
        user_id = "test_user_123"
        statement = "I love jazz concerts in Amsterdam"
        
        preference_ids = await preference_learner.learn_from_statement(
            user_id=user_id,
            statement=statement,
            context={"conversation_id": "conv_456"}
        )
        
        assert len(preference_ids) > 0
        assert user_id in preference_learner.preferences_cache
        
        # Check that preferences were extracted
        preferences = preference_learner.preferences_cache[user_id]
        assert len(preferences) > 0
        
        # Should have extracted genre and location preferences
        genre_prefs = [p for p in preferences.values() if p.category == 'genre']
        location_prefs = [p for p in preferences.values() if p.category == 'location']
        
        assert len(genre_prefs) > 0
        assert len(location_prefs) > 0
    
    async def test_learn_from_statement_negative_preference(self, preference_learner):
        """Test extraction of negative preferences."""
        user_id = "test_user_123"
        statement = "I don't like rock music"
        
        preference_ids = await preference_learner.learn_from_statement(
            user_id=user_id,
            statement=statement
        )
        
        preferences = preference_learner.preferences_cache[user_id]
        rock_prefs = [p for p in preferences.values() if 'rock' in p.value.lower()]
        
        assert len(rock_prefs) > 0
        rock_pref = rock_prefs[0]
        assert rock_pref.preference_type == PreferenceType.NEGATIVE
    
    async def test_learn_from_statement_empty_statement(self, preference_learner):
        """Test handling of empty statements."""
        user_id = "test_user_123"
        
        preference_ids = await preference_learner.learn_from_statement(
            user_id=user_id,
            statement="",
            context={}
        )
        
        assert len(preference_ids) == 0
    
    async def test_learn_from_statement_disabled(self, preference_learner):
        """Test behavior when explicit learning is disabled."""
        user_id = "test_user_123"
        
        with patch.dict(LEARNING_CONFIG, {'explicit_learning_enabled': False}):
            preference_ids = await preference_learner.learn_from_statement(
                user_id=user_id,
                statement="I love jazz music"
            )
        
        assert len(preference_ids) == 0


class TestBatchLearning:
    """Test batch learning operations."""
    
    async def test_batch_learn_success(self, preference_learner):
        """Test successful batch learning."""
        user_id = "test_user_123"
        interactions = [
            {"type": "event_click", "data": {"event_id": "evt_1", "categories": ["jazz"]}},
            {"type": "event_save", "data": {"event_id": "evt_2", "categories": ["rock"]}},
            {"type": "search_query", "data": {"query": "concerts Amsterdam"}}
        ]
        
        results = await preference_learner.batch_learn(user_id, interactions)
        
        assert results["processed"] == 3
        assert results["failed"] == 0
        assert len(results["signal_ids"]) == 3
        assert results["preferences_updated"] >= 0
    
    async def test_batch_learn_partial_failure(self, preference_learner):
        """Test batch learning with some failures."""
        user_id = "test_user_123"
        interactions = [
            {"type": "event_click", "data": {"event_id": "evt_1"}},
            {"type": "invalid_type", "data": {}},  # This should fail
            {"type": "event_save", "data": {"event_id": "evt_2"}}
        ]
        
        with patch.object(preference_learner, 'learn_from_interaction', 
                         side_effect=[AsyncMock(return_value="sig_1"), 
                                    Exception("Invalid type"),
                                    AsyncMock(return_value="sig_3")]):
            results = await preference_learner.batch_learn(user_id, interactions)
        
        assert results["processed"] == 2
        assert results["failed"] == 1


class TestPreferenceRetrieval:
    """Test preference retrieval and filtering."""
    
    async def test_get_preferences_success(self, preference_learner):
        """Test successful preference retrieval."""
        user_id = "test_user_123"
        
        # Add some test preferences
        test_pref = LearnedPreference(
            preference_id="pref_123",
            user_id=user_id,
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.8,
            signal_count=5,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {"pref_123": test_pref}
        
        preferences = await preference_learner.get_preferences(user_id)
        
        assert len(preferences) == 1
        assert "pref_123" in preferences
        assert preferences["pref_123"].value == "jazz"
    
    async def test_get_preferences_category_filter(self, preference_learner):
        """Test preference retrieval with category filter."""
        user_id = "test_user_123"
        
        # Add preferences in different categories
        jazz_pref = LearnedPreference(
            preference_id="pref_jazz",
            user_id=user_id,
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.8,
            signal_count=5,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        location_pref = LearnedPreference(
            preference_id="pref_amsterdam",
            user_id=user_id,
            category="location",
            key="location_amsterdam",
            value="amsterdam",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.7,
            signal_count=3,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {
            "pref_jazz": jazz_pref,
            "pref_amsterdam": location_pref
        }
        
        # Filter by genre category
        genre_preferences = await preference_learner.get_preferences(user_id, category="genre")
        
        assert len(genre_preferences) == 1
        assert "pref_jazz" in genre_preferences
    
    async def test_get_preferences_confidence_threshold(self, preference_learner):
        """Test confidence threshold filtering."""
        user_id = "test_user_123"
        
        # Add preferences with different confidence levels
        high_conf_pref = LearnedPreference(
            preference_id="pref_high",
            user_id=user_id,
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.8,  # Above threshold
            signal_count=5,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        low_conf_pref = LearnedPreference(
            preference_id="pref_low",
            user_id=user_id,
            category="genre",
            key="genre_rock",
            value="rock",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.2,  # Below threshold
            signal_count=1,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {
            "pref_high": high_conf_pref,
            "pref_low": low_conf_pref
        }
        
        preferences = await preference_learner.get_preferences(user_id)
        
        # Should only return high confidence preference
        assert len(preferences) == 1
        assert "pref_high" in preferences
    
    async def test_get_preferences_empty_cache(self, preference_learner):
        """Test preference retrieval with empty cache."""
        user_id = "test_user_123"
        
        preferences = await preference_learner.get_preferences(user_id)
        
        assert len(preferences) == 0


class TestPreferenceConfidence:
    """Test preference confidence operations."""
    
    async def test_get_preference_confidence_success(self, preference_learner):
        """Test getting confidence for existing preference."""
        user_id = "test_user_123"
        preference_key = "genre_jazz"
        
        test_pref = LearnedPreference(
            preference_id="pref_123",
            user_id=user_id,
            category="genre",
            key=preference_key,
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.75,
            signal_count=5,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now(),
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {preference_key: test_pref}
        
        confidence = await preference_learner.get_preference_confidence(user_id, preference_key)
        
        assert confidence == 0.75
    
    async def test_get_preference_confidence_not_found(self, preference_learner):
        """Test getting confidence for non-existent preference."""
        user_id = "test_user_123"
        preference_key = "nonexistent_key"
        
        confidence = await preference_learner.get_preference_confidence(user_id, preference_key)
        
        assert confidence == 0.0


class TestPreferenceDecay:
    """Test preference decay functionality."""
    
    async def test_decay_preferences_success(self, preference_learner):
        """Test successful preference decay."""
        user_id = "test_user_123"
        
        # Create preference with old timestamp
        old_timestamp = datetime.now() - timedelta(days=45)
        test_pref = LearnedPreference(
            preference_id="pref_123",
            user_id=user_id,
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.8,
            signal_count=5,
            last_signal=old_timestamp,
            learned_from=LearningSource.IMPLICIT,
            first_seen=old_timestamp,
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {"pref_123": test_pref}
        
        decayed_count = await preference_learner.decay_preferences(user_id)
        
        assert decayed_count == 1
        # Confidence should be reduced but not to zero
        assert preference_learner.preferences_cache[user_id]["pref_123"].confidence < 0.8
        assert preference_learner.preferences_cache[user_id]["pref_123"].confidence > 0.0
    
    async def test_decay_preferences_deactivation(self, preference_learner):
        """Test preference deactivation when confidence drops too low."""
        user_id = "test_user_123"
        
        # Create preference with very old timestamp and low initial confidence
        very_old_timestamp = datetime.now() - timedelta(days=180)
        test_pref = LearnedPreference(
            preference_id="pref_123",
            user_id=user_id,
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.3,  # Low initial confidence
            signal_count=2,
            last_signal=very_old_timestamp,
            learned_from=LearningSource.IMPLICIT,
            first_seen=very_old_timestamp,
            update_count=1
        )
        
        preference_learner.preferences_cache[user_id] = {"pref_123": test_pref}
        
        await preference_learner.decay_preferences(user_id)
        
        # Should be deactivated
        assert preference_learner.preferences_cache[user_id]["pref_123"].active is False


class TestPreferenceReset:
    """Test preference reset operations."""
    
    async def test_reset_preferences_all(self, preference_learner):
        """Test resetting all preferences for user."""
        user_id = "test_user_123"
        
        # Add test preferences
        preference_learner.preferences_cache[user_id] = {"pref_1": Mock(), "pref_2": Mock()}
        preference_learner.signals_cache[user_id] = [Mock(), Mock()]
        
        success = await preference_learner.reset_preferences(user_id)
        
        assert success is True
        assert len(preference_learner.preferences_cache[user_id]) == 0
        assert len(preference_learner.signals_cache[user_id]) == 0
    
    async def test_reset_preferences_category(self, preference_learner):
        """Test resetting preferences for specific category."""
        user_id = "test_user_123"
        
        # Add preferences in different categories
        jazz_pref = Mock()
        jazz_pref.category = "genre"
        location_pref = Mock()
        location_pref.category = "location"
        
        preference_learner.preferences_cache[user_id] = {
            "pref_jazz": jazz_pref,
            "pref_location": location_pref
        }
        
        success = await preference_learner.reset_preferences(user_id, category="genre")
        
        assert success is True
        # Should only have location preference left
        assert len(preference_learner.preferences_cache[user_id]) == 1
        assert "pref_location" in preference_learner.preferences_cache[user_id]
    
    async def test_reset_preferences_error_handling(self, preference_learner):
        """Test error handling in preference reset."""
        user_id = "test_user_123"
        
        # Simulate error by making cache access fail
        with patch.object(preference_learner.preferences_cache, '__getitem__', 
                         side_effect=Exception("Cache error")):
            success = await preference_learner.reset_preferences(user_id)
        
        assert success is False


class TestConfidenceCalculation:
    """Test confidence calculation methods."""
    
    def test_calculate_confidence_basic(self, preference_learner):
        """Test basic confidence calculation."""
        signals = [0.8, 0.7, 0.9]  # Consistent positive signals
        signal_count = 3
        
        confidence = preference_learner._calculate_confidence(signals, signal_count)
        
        assert 0.0 <= confidence <= 1.0
        assert confidence > 0.5  # Should be reasonably high for consistent signals
    
    def test_calculate_confidence_empty_signals(self, preference_learner):
        """Test confidence calculation with empty signals."""
        signals = []
        signal_count = 0
        
        confidence = preference_learner._calculate_confidence(signals, signal_count)
        
        assert confidence == 0.0
    
    def test_calculate_confidence_mixed_signals(self, preference_learner):
        """Test confidence calculation with mixed signals."""
        signals = [0.8, -0.3, 0.6, -0.1]  # Mixed positive and negative
        signal_count = 4
        
        confidence = preference_learner._calculate_confidence(signals, signal_count)
        
        # Should be lower than pure positive signals
        assert 0.0 <= confidence <= 1.0
        assert confidence < 0.8


class TestDecayFunction:
    """Test time decay functionality."""
    
    def test_apply_decay_recent(self, preference_learner):
        """Test decay for recent preferences."""
        test_pref = Mock()
        test_pref.confidence = 0.8
        
        # Recent preference (1 day old)
        new_confidence = preference_learner._apply_decay(test_pref, 1)
        
        # Should have minimal decay
        assert new_confidence > 0.75
        assert new_confidence < 0.8
    
    def test_apply_decay_old(self, preference_learner):
        """Test decay for old preferences."""
        test_pref = Mock()
        test_pref.confidence = 0.8
        
        # Old preference (180 days old, 2x half-life)
        new_confidence = preference_learner._apply_decay(test_pref, 180)
        
        # Should have significant decay (approximately 0.8 * 0.25 = 0.2)
        assert new_confidence < 0.3
        assert new_confidence >= 0.1  # Minimum threshold
    
    def test_apply_decay_minimum_threshold(self, preference_learner):
        """Test decay minimum threshold."""
        test_pref = Mock()
        test_pref.confidence = 0.2
        
        # Very old preference
        new_confidence = preference_learner._apply_decay(test_pref, 500)
        
        # Should not go below minimum
        assert new_confidence >= LEARNING_CONFIG['min_confidence']
