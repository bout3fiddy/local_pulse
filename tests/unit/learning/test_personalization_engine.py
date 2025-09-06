"""
Tests for PersonalizationEngine - Preference Application System

Tests cover:
    - Search result personalization
    - Recommendation generation
    - Response adaptation
    - Personalization explanation
    - Strategy application
    - Diversity preservation
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
from dataclasses import dataclass

from de_onderbuik_v4.core.learning.personalization_engine import (
    PersonalizationEngine,
    PersonalizationContext,
    PersonalizationStrategy,
    PersonalizedResult,
    PersonalizationExplanation
)
from de_onderbuik_v4.core.learning.preference_learner import (
    PreferenceLearner,
    LearnedPreference,
    PreferenceType,
    LearningSource
)
from de_onderbuik_v4.core.models.event_model import EventModel


@dataclass
class MockEvent:
    """Mock event for testing."""
    id: str
    title: str
    categories: list
    location: str
    popularity_score: float
    start_time: datetime = None
    price: float = 0.0
    venue: Mock = None

    def __post_init__(self):
        if self.venue is None:
            self.venue = Mock()
            self.venue.name = "Test Venue"


@pytest.fixture
def mock_preference_learner():
    """Create mock preference learner."""
    learner = Mock(spec=PreferenceLearner)
    learner.initialize = AsyncMock()
    learner.get_preferences = AsyncMock(return_value={})
    return learner


@pytest.fixture
async def personalization_engine(mock_preference_learner):
    """Create personalization engine with mocked dependencies."""
    engine = PersonalizationEngine(mock_preference_learner)
    await engine.initialize()
    return engine


@pytest.fixture
def sample_events():
    """Create sample events for testing."""
    return [
        MockEvent(
            id="evt_1",
            title="Jazz Concert",
            categories=["jazz", "music"],
            location="Amsterdam",
            popularity_score=0.8,
            start_time=datetime.now() + timedelta(days=1, hours=19),
            price=25.0
        ),
        MockEvent(
            id="evt_2", 
            title="Rock Festival",
            categories=["rock", "music"],
            location="Rotterdam",
            popularity_score=0.9,
            start_time=datetime.now() + timedelta(days=2, hours=20),
            price=45.0
        ),
        MockEvent(
            id="evt_3",
            title="Classical Performance",
            categories=["classical", "music"],
            location="Utrecht",
            popularity_score=0.6,
            start_time=datetime.now() + timedelta(days=3, hours=15),
            price=35.0
        )
    ]


@pytest.fixture
def sample_preferences():
    """Create sample learned preferences."""
    return {
        "pref_jazz": LearnedPreference(
            preference_id="pref_jazz",
            user_id="test_user",
            category="genre",
            key="genre_jazz",
            value="jazz",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.8,
            signal_count=5,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now() - timedelta(days=10),
            update_count=3
        ),
        "pref_amsterdam": LearnedPreference(
            preference_id="pref_amsterdam",
            user_id="test_user",
            category="location",
            key="location_amsterdam",
            value="amsterdam",
            preference_type=PreferenceType.POSITIVE,
            confidence=0.7,
            signal_count=4,
            last_signal=datetime.now(),
            learned_from=LearningSource.EXPLICIT,
            first_seen=datetime.now() - timedelta(days=5),
            update_count=2
        ),
        "pref_no_rock": LearnedPreference(
            preference_id="pref_no_rock",
            user_id="test_user",
            category="genre",
            key="genre_rock",
            value="rock",
            preference_type=PreferenceType.NEGATIVE,
            confidence=0.6,
            signal_count=3,
            last_signal=datetime.now(),
            learned_from=LearningSource.IMPLICIT,
            first_seen=datetime.now() - timedelta(days=7),
            update_count=1
        )
    }


class TestPersonalizationEngineInitialization:
    """Test personalization engine initialization."""
    
    async def test_initialize_success(self, mock_preference_learner):
        """Test successful initialization."""
        engine = PersonalizationEngine(mock_preference_learner)
        
        await engine.initialize()
        
        assert engine.initialized is True
        mock_preference_learner.initialize.assert_called_once()
    
    async def test_initialize_idempotent(self, personalization_engine):
        """Test initialization is idempotent."""
        learner = personalization_engine.preference_learner
        
        await personalization_engine.initialize()
        
        # Should not call initialize again
        assert learner.initialize.call_count == 1


class TestSearchResultPersonalization:
    """Test search result personalization."""
    
    async def test_personalize_search_results_no_results(self, personalization_engine):
        """Test personalization with empty results."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id)
        
        results, explanation = await personalization_engine.personalize_search_results(
            user_id, [], context
        )
        
        assert len(results) == 0
        assert explanation.total_items == 0
        assert explanation.personalized_items == 0
    
    async def test_personalize_search_results_no_preferences(self, personalization_engine, sample_events):
        """Test personalization with no user preferences."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id)
        
        # Mock no preferences
        personalization_engine.preference_learner.get_preferences.return_value = {}
        
        results, explanation = await personalization_engine.personalize_search_results(
            user_id, sample_events, context
        )
        
        assert len(results) == len(sample_events)
        assert explanation.total_items == len(sample_events)
        assert explanation.personalized_items == 0
        assert len(explanation.preferences_used) == 0
    
    async def test_personalize_search_results_with_preferences(self, personalization_engine, 
                                                             sample_events, sample_preferences):
        """Test personalization with user preferences."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.BALANCED)
        
        # Mock preferences
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        results, explanation = await personalization_engine.personalize_search_results(
            user_id, sample_events, context
        )
        
        assert len(results) == len(sample_events)
        assert explanation.total_items == len(sample_events)
        assert explanation.personalized_items > 0
        assert len(explanation.preferences_used) > 0
        
        # Jazz event should be boosted (positive preference)
        jazz_event = next(e for e in results if "jazz" in e.title.lower())
        assert hasattr(jazz_event, '_personalized_score')
        assert jazz_event._personalized_score > jazz_event.popularity_score
        
        # Rock event should be penalized (negative preference)
        rock_event = next(e for e in results if "rock" in e.title.lower())
        assert hasattr(rock_event, '_personalized_score')
        assert rock_event._personalized_score < rock_event.popularity_score
    
    async def test_personalize_search_results_conservative_strategy(self, personalization_engine,
                                                                  sample_events, sample_preferences):
        """Test conservative personalization strategy."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.CONSERVATIVE)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        results, explanation = await personalization_engine.personalize_search_results(
            user_id, sample_events, context
        )
        
        # Conservative strategy should apply smaller boosts
        jazz_event = next(e for e in results if "jazz" in e.title.lower())
        boost = jazz_event._personalization_boost
        
        # Boost should be limited by conservative max_boost (0.2)
        assert abs(boost) <= 0.2
    
    async def test_personalize_search_results_aggressive_strategy(self, personalization_engine,
                                                                sample_events, sample_preferences):
        """Test aggressive personalization strategy."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.AGGRESSIVE)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        results, explanation = await personalization_engine.personalize_search_results(
            user_id, sample_events, context
        )
        
        # Aggressive strategy should apply larger boosts
        jazz_event = next(e for e in results if "jazz" in e.title.lower())
        boost = jazz_event._personalization_boost
        
        # Boost should be larger than conservative
        assert abs(boost) > 0.2


class TestRecommendationGeneration:
    """Test recommendation generation."""
    
    async def test_generate_recommendations_no_preferences(self, personalization_engine, sample_events):
        """Test recommendation generation with no preferences."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id)
        
        personalization_engine.preference_learner.get_preferences.return_value = {}
        
        recommendations, explanation = await personalization_engine.generate_recommendations(
            user_id, sample_events, context, max_recommendations=2
        )
        
        # Should return top events by popularity
        assert len(recommendations) <= 2
        assert explanation.total_items == len(sample_events)
        assert len(explanation.preferences_used) == 0
    
    async def test_generate_recommendations_with_preferences(self, personalization_engine,
                                                           sample_events, sample_preferences):
        """Test recommendation generation with preferences."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        recommendations, explanation = await personalization_engine.generate_recommendations(
            user_id, sample_events, context, max_recommendations=2
        )
        
        assert len(recommendations) <= 2
        assert explanation.total_items == len(sample_events)
        assert len(explanation.preferences_used) > 0
        
        # Jazz event should be prioritized due to positive preference
        recommended_titles = [r.title.lower() for r in recommendations]
        assert any("jazz" in title for title in recommended_titles)
    
    async def test_generate_recommendations_balanced_strategy(self, personalization_engine,
                                                            sample_events, sample_preferences):
        """Test balanced recommendation strategy."""
        user_id = "test_user"
        context = PersonalizationContext(user_id=user_id, strategy=PersonalizationStrategy.BALANCED)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        recommendations, explanation = await personalization_engine.generate_recommendations(
            user_id, sample_events, context, max_recommendations=3
        )
        
        # Balanced strategy should include mix of preference-based and popular items
        assert len(recommendations) <= 3
        
        # Should have both jazz (preferred) and some diversity
        titles = [r.title.lower() for r in recommendations]
        has_jazz = any("jazz" in title for title in titles)
        has_other = any("jazz" not in title for title in titles)
        
        assert has_jazz  # Should include preferred content
        # In balanced mode with 3 recommendations, should have some diversity


class TestResponseAdaptation:
    """Test conversation response adaptation."""
    
    async def test_adapt_response_no_preferences(self, personalization_engine):
        """Test response adaptation with no preferences."""
        user_id = "test_user"
        original_response = "Here are some events you might like."
        context = PersonalizationContext(user_id=user_id)
        
        personalization_engine.preference_learner.get_preferences.return_value = {}
        
        adapted_response = await personalization_engine.adapt_response(
            user_id, original_response, context
        )
        
        # Should return original response unchanged
        assert adapted_response == original_response
    
    async def test_adapt_response_with_preferences(self, personalization_engine, sample_preferences):
        """Test response adaptation with preferences."""
        user_id = "test_user"
        original_response = "I recommend checking out these events."
        context = PersonalizationContext(user_id=user_id)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        adapted_response = await personalization_engine.adapt_response(
            user_id, original_response, context
        )
        
        # Should include personalized content
        assert len(adapted_response) > len(original_response)
        assert "jazz" in adapted_response.lower()  # Should mention preferred genre
    
    async def test_adapt_response_location_preferences(self, personalization_engine, sample_preferences):
        """Test response adaptation with location preferences."""
        user_id = "test_user"
        original_response = "Here are some events in different locations."
        context = PersonalizationContext(user_id=user_id)
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        adapted_response = await personalization_engine.adapt_response(
            user_id, original_response, context
        )
        
        # Should mention preferred location
        assert "amsterdam" in adapted_response.lower()


class TestPersonalizationExplanation:
    """Test personalization explanation generation."""
    
    async def test_explain_personalization_no_preferences(self, personalization_engine):
        """Test explanation with no applied preferences."""
        user_id = "test_user"
        item = sample_events()[0]
        
        explanation = await personalization_engine.explain_personalization(
            user_id, item, []
        )
        
        assert "general interests" in explanation.lower()
    
    async def test_explain_personalization_single_preference(self, personalization_engine, sample_preferences):
        """Test explanation with single applied preference."""
        user_id = "test_user"
        item = sample_events()[0]  # Jazz event
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        explanation = await personalization_engine.explain_personalization(
            user_id, item, ["pref_jazz"]
        )
        
        assert "interested in jazz" in explanation.lower()
        assert explanation.endswith(".")
    
    async def test_explain_personalization_multiple_preferences(self, personalization_engine, sample_preferences):
        """Test explanation with multiple applied preferences."""
        user_id = "test_user"
        item = sample_events()[0]  # Jazz event in Amsterdam
        
        personalization_engine.preference_learner.get_preferences.return_value = sample_preferences
        
        explanation = await personalization_engine.explain_personalization(
            user_id, item, ["pref_jazz", "pref_amsterdam"]
        )
        
        assert "interested in jazz" in explanation.lower()
        assert "prefer events in amsterdam" in explanation.lower()
        assert " and " in explanation  # Should connect multiple reasons


class TestPreferenceBoostCalculation:
    """Test preference boost calculation methods."""
    
    def test_calculate_preference_boost_genre_match(self, personalization_engine, sample_preferences):
        """Test boost calculation for genre preference."""
        event = MockEvent(
            id="evt_1",
            title="Jazz Concert",
            categories=["jazz", "music"],
            location="Amsterdam",
            popularity_score=0.8
        )
        
        jazz_preference = sample_preferences["pref_jazz"]
        strategy_config = {'preference_weight': 0.5}
        
        boost = personalization_engine._calculate_preference_boost(
            event, jazz_preference, strategy_config
        )
        
        assert boost > 0  # Should be positive boost for matching genre
    
    def test_calculate_preference_boost_location_match(self, personalization_engine, sample_preferences):
        """Test boost calculation for location preference."""
        event = MockEvent(
            id="evt_1",
            title="Concert",
            categories=["music"],
            location="Amsterdam Central",
            popularity_score=0.8
        )
        
        location_preference = sample_preferences["pref_amsterdam"]
        strategy_config = {'preference_weight': 0.5}
        
        boost = personalization_engine._calculate_preference_boost(
            event, location_preference, strategy_config
        )
        
        assert boost > 0  # Should be positive boost for matching location
    
    def test_calculate_preference_boost_negative_preference(self, personalization_engine, sample_preferences):
        """Test boost calculation for negative preference."""
        event = MockEvent(
            id="evt_1",
            title="Rock Concert",
            categories=["rock", "music"],
            location="Amsterdam",
            popularity_score=0.8
        )
        
        negative_preference = sample_preferences["pref_no_rock"]
        strategy_config = {'preference_weight': 0.5}
        
        boost = personalization_engine._calculate_preference_boost(
            event, negative_preference, strategy_config
        )
        
        assert boost < 0  # Should be negative boost for disliked genre
    
    def test_calculate_preference_boost_no_match(self, personalization_engine, sample_preferences):
        """Test boost calculation when preference doesn't match."""
        event = MockEvent(
            id="evt_1",
            title="Classical Concert",
            categories=["classical", "music"],
            location="Rotterdam",
            popularity_score=0.8
        )
        
        jazz_preference = sample_preferences["pref_jazz"]
        strategy_config = {'preference_weight': 0.5}
        
        boost = personalization_engine._calculate_preference_boost(
            event, jazz_preference, strategy_config
        )
        
        assert boost == 0.0  # Should be no boost for non-matching preference


class TestTimeBoostCalculation:
    """Test time-based preference boost calculation."""
    
    def test_calculate_time_boost_evening_preference(self, personalization_engine):
        """Test evening time preference boost."""
        # Event at 7 PM (evening)
        event_time = datetime.now().replace(hour=19, minute=0)
        event = MockEvent(
            id="evt_1",
            title="Concert",
            categories=["music"],
            location="Amsterdam",
            popularity_score=0.8,
            start_time=event_time
        )
        
        boost = personalization_engine._calculate_time_boost(event, "evening")
        
        assert boost == 1.0  # Perfect match
    
    def test_calculate_time_boost_no_match(self, personalization_engine):
        """Test time preference with no match."""
        # Event at 2 PM (afternoon)
        event_time = datetime.now().replace(hour=14, minute=0)
        event = MockEvent(
            id="evt_1",
            title="Concert",
            categories=["music"],
            location="Amsterdam",
            popularity_score=0.8,
            start_time=event_time
        )
        
        boost = personalization_engine._calculate_time_boost(event, "evening")
        
        assert boost == 0.0  # No match
    
    def test_calculate_time_boost_no_time(self, personalization_engine):
        """Test time boost calculation with no event time."""
        event = MockEvent(
            id="evt_1",
            title="Concert",
            categories=["music"],
            location="Amsterdam",
            popularity_score=0.8,
            start_time=None
        )
        
        boost = personalization_engine._calculate_time_boost(event, "evening")
        
        assert boost == 0.0  # No time available


class TestPriceBoostCalculation:
    """Test price-based preference boost calculation."""
    
    def test_calculate_price_boost_perfect_match(self, personalization_engine):
        """Test price boost with perfect match."""
        event_price = 15.0  # Within cheap range (0-20)
        
        boost = personalization_engine._calculate_price_boost(event_price, "cheap")
        
        assert boost == 1.0  # Perfect match
    
    def test_calculate_price_boost_near_match(self, personalization_engine):
        """Test price boost with near match."""
        event_price = 25.0  # Slightly above cheap range
        
        boost = personalization_engine._calculate_price_boost(event_price, "cheap")
        
        assert 0.0 < boost < 1.0  # Partial match
    
    def test_calculate_price_boost_no_match(self, personalization_engine):
        """Test price boost with no match."""
        event_price = 200.0  # Way above cheap range
        
        boost = personalization_engine._calculate_price_boost(event_price, "cheap")
        
        assert boost == 0.0  # No match
    
    def test_calculate_price_boost_free_events(self, personalization_engine):
        """Test price boost for free events."""
        event_price = 0.0
        
        boost = personalization_engine._calculate_price_boost(event_price, "free")
        
        assert boost == 1.0  # Perfect match for free preference


class TestDiversityPreservation:
    """Test diversity preservation in personalized results."""
    
    def test_should_preserve_diversity_balanced(self, personalization_engine):
        """Test diversity preservation decision for balanced strategy."""
        strategy = PersonalizationStrategy.BALANCED
        preferences_used = [{"preference_id": "pref_1"}]  # Some preferences used
        
        should_preserve = personalization_engine._should_preserve_diversity(
            strategy, preferences_used
        )
        
        assert should_preserve is True  # Balanced strategy with preferences should preserve diversity
    
    def test_should_preserve_diversity_no_preferences(self, personalization_engine):
        """Test diversity preservation with no preferences used."""
        strategy = PersonalizationStrategy.BALANCED
        preferences_used = []  # No preferences used
        
        should_preserve = personalization_engine._should_preserve_diversity(
            strategy, preferences_used
        )
        
        assert should_preserve is False  # No need to preserve diversity if no personalization
    
    def test_preserve_diversity_implementation(self, personalization_engine, sample_events):
        """Test diversity preservation implementation."""
        # Create personalized results (assume all jazz events)
        personalized_results = [sample_events[0]]  # Only jazz event
        original_results = sample_events  # All events
        
        diverse_results = personalization_engine._preserve_diversity(
            personalized_results, original_results
        )
        
        # Should include some original high-ranking events for diversity
        assert len(diverse_results) >= len(personalized_results)
        
        # Should include the original jazz event
        jazz_ids = [e.id for e in diverse_results if "jazz" in e.title.lower()]
        assert len(jazz_ids) > 0
