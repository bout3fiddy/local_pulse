"""
Tests for PreferenceTracker - Implicit Preference Learning

Purpose:
    Test suite for PreferenceTracker covering interaction tracking,
    preference inference, and behavioral learning algorithms.

Test Coverage:
    - Interaction tracking and storage
    - Time decay calculations
    - Preference extraction algorithms
    - Confidence scoring
    - Category/location/price/time/venue preferences

Navigation Guide:
    1. Setup and fixtures (lines 50-100)
    2. Interaction tracking tests (lines 101-200)
    3. Preference inference tests (lines 201-400)
    4. Time decay tests (lines 401-500)
    5. Edge cases and performance (lines 501-600)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta
from collections import defaultdict
import math

from de_onderbuik_v4.core.profile.preference_tracker import (
    PreferenceTracker,
    InteractionRecord,
    PreferenceScore,
    PreferenceProfile,
    PREFERENCE_CONFIG
)
from de_onderbuik_v4.core.collections.users_collection import UsersCollection
from de_onderbuik_v4.core.models.user_model import UserModel, UserPreferences

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_db_manager():
    """Mock ChromaDB manager."""
    manager = Mock()
    return manager

@pytest.fixture
def mock_users_collection():
    """Mock users collection."""
    collection = Mock(spec=UsersCollection)
    collection.initialize = AsyncMock()
    collection.update_preferences = AsyncMock(return_value=True)
    return collection

@pytest.fixture
def preference_tracker(mock_db_manager):
    """PreferenceTracker instance with mocked dependencies."""
    tracker = PreferenceTracker(mock_db_manager)
    return tracker

@pytest.fixture
def sample_interactions():
    """Sample interaction records for testing."""
    now = datetime.now()
    return [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="search",
            timestamp=now - timedelta(days=1),
            data={"query": "jazz concerts Amsterdam"},
            weight=1.0
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=now - timedelta(hours=12),
            data={"event_id": "evt_123", "categories": ["music"], "price": 25},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_3",
            user_id="usr_test",
            interaction_type="venue_interest",
            timestamp=now - timedelta(hours=6),
            data={"venue_name": "Concertgebouw", "location": "Amsterdam"},
            weight=1.5
        ),
        InteractionRecord(
            interaction_id="int_4",
            user_id="usr_test",
            interaction_type="search",
            timestamp=now - timedelta(hours=2),
            data={"query": "rock concerts", "location": "Rotterdam"},
            weight=1.0
        )
    ]

# ============================================================================
# INTERACTION TRACKING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_track_interaction_search(preference_tracker, mock_users_collection):
    """Test tracking search interaction."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute
    interaction_id = await preference_tracker.track_interaction(
        user_id="usr_test",
        interaction_type="search",
        data={"query": "jazz concerts"}
    )
    
    # Assert
    assert interaction_id.startswith("int_usr_test_")
    assert "usr_test" in preference_tracker.interactions
    assert len(preference_tracker.interactions["usr_test"]) == 1
    
    interaction = preference_tracker.interactions["usr_test"][0]
    assert interaction.interaction_type == "search"
    assert interaction.data["query"] == "jazz concerts"
    assert interaction.weight == 1.0  # Default search weight

@pytest.mark.asyncio
async def test_track_interaction_event_click(preference_tracker, mock_users_collection):
    """Test tracking event click interaction."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute
    interaction_id = await preference_tracker.track_interaction(
        user_id="usr_test",
        interaction_type="event_click",
        data={"event_id": "evt_123", "categories": ["music"]}
    )
    
    # Assert
    interaction = preference_tracker.interactions["usr_test"][0]
    assert interaction.interaction_type == "event_click"
    assert interaction.weight == 2.0  # Higher weight for clicks

@pytest.mark.asyncio
async def test_track_interaction_limit_per_user(preference_tracker, mock_users_collection):
    """Test that interactions are limited per user."""
    # Setup
    preference_tracker.users = mock_users_collection
    max_interactions = PREFERENCE_CONFIG['max_interactions_per_user']
    
    # Execute - add more than max interactions
    for i in range(max_interactions + 10):
        await preference_tracker.track_interaction(
            user_id="usr_test",
            interaction_type="search",
            data={"query": f"query_{i}"}
        )
    
    # Assert - should be limited to max
    assert len(preference_tracker.interactions["usr_test"]) == max_interactions

@pytest.mark.asyncio
async def test_track_interaction_triggers_preference_update(preference_tracker, mock_users_collection):
    """Test that tracking interactions triggers preference updates."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute - add 5 interactions (triggers update every 5)
    for i in range(5):
        await preference_tracker.track_interaction(
            user_id="usr_test",
            interaction_type="search",
            data={"query": f"music query {i}"}
        )
    
    # Assert - preference update should be called
    mock_users_collection.update_preferences.assert_called()

# ============================================================================
# TIME DECAY TESTS
# ============================================================================

def test_apply_time_decay(preference_tracker, sample_interactions):
    """Test time decay application to interactions."""
    # Execute
    decayed = preference_tracker._apply_time_decay(sample_interactions)
    
    # Assert
    assert len(decayed) <= len(sample_interactions)  # Some may be filtered out
    
    # Check that more recent interactions have higher weights
    if len(decayed) >= 2:
        # Sort by timestamp (most recent first)
        sorted_interactions = sorted(decayed, key=lambda x: x.timestamp, reverse=True)
        
        # More recent should have higher or equal weight
        for i in range(len(sorted_interactions) - 1):
            assert sorted_interactions[i].weight >= sorted_interactions[i + 1].weight * 0.5  # Allow some variance

def test_apply_time_decay_filters_old_interactions(preference_tracker):
    """Test that very old interactions are filtered out."""
    # Setup - create very old interaction
    old_interaction = InteractionRecord(
        interaction_id="old_int",
        user_id="usr_test",
        interaction_type="search",
        timestamp=datetime.now() - timedelta(days=365),  # 1 year old
        data={"query": "old search"},
        weight=1.0
    )
    
    # Execute
    decayed = preference_tracker._apply_time_decay([old_interaction])
    
    # Assert - should be filtered out due to low weight after decay
    assert len(decayed) == 0

def test_apply_time_decay_preserves_recent_interactions(preference_tracker):
    """Test that recent interactions are preserved."""
    # Setup - create recent interaction
    recent_interaction = InteractionRecord(
        interaction_id="recent_int",
        user_id="usr_test",
        interaction_type="search",
        timestamp=datetime.now() - timedelta(hours=1),
        data={"query": "recent search"},
        weight=1.0
    )
    
    # Execute
    decayed = preference_tracker._apply_time_decay([recent_interaction])
    
    # Assert - should be preserved with minimal decay
    assert len(decayed) == 1
    assert decayed[0].weight >= 0.9  # Minimal decay for recent interaction

# ============================================================================
# CATEGORY PREFERENCE TESTS
# ============================================================================

def test_extract_category_preferences(preference_tracker, sample_interactions):
    """Test extracting category preferences from interactions."""
    # Execute
    preferences = preference_tracker._extract_category_preferences(sample_interactions)
    
    # Assert
    assert len(preferences) > 0
    
    # Check for music category (from event_click)
    music_pref = None
    for key, pref in preferences.items():
        if pref.value == "music":
            music_pref = pref
            break
    
    assert music_pref is not None
    assert music_pref.preference_type == "category"
    assert music_pref.score > 0
    assert music_pref.confidence > 0

def test_infer_categories_from_query(preference_tracker):
    """Test inferring categories from search queries."""
    # Test music queries
    music_categories = preference_tracker._infer_categories_from_query("jazz concert tonight")
    assert "music" in music_categories
    
    # Test arts queries
    arts_categories = preference_tracker._infer_categories_from_query("art exhibition gallery")
    assert "arts" in arts_categories
    
    # Test theater queries
    theater_categories = preference_tracker._infer_categories_from_query("theater play drama")
    assert "theater" in theater_categories
    
    # Test multiple categories
    multi_categories = preference_tracker._infer_categories_from_query("music and art festival")
    assert "music" in multi_categories
    assert "arts" in multi_categories

def test_infer_categories_no_match(preference_tracker):
    """Test category inference with no matching keywords."""
    # Execute
    categories = preference_tracker._infer_categories_from_query("random text xyz")
    
    # Assert
    assert len(categories) == 0

# ============================================================================
# LOCATION PREFERENCE TESTS
# ============================================================================

def test_extract_location_preferences(preference_tracker, sample_interactions):
    """Test extracting location preferences from interactions."""
    # Execute
    preferences = preference_tracker._extract_location_preferences(sample_interactions)
    
    # Assert
    assert len(preferences) > 0
    
    # Check for Amsterdam (appears in multiple interactions)
    amsterdam_pref = None
    for key, pref in preferences.items():
        if pref.value == "Amsterdam":
            amsterdam_pref = pref
            break
    
    assert amsterdam_pref is not None
    assert amsterdam_pref.preference_type == "location"
    assert amsterdam_pref.score > 0

def test_extract_location_preferences_various_sources(preference_tracker):
    """Test location extraction from various interaction types."""
    # Setup interactions with different location sources
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="search",
            timestamp=datetime.now(),
            data={"location": "Amsterdam"},
            weight=1.0
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"city": "Rotterdam"},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_3",
            user_id="usr_test",
            interaction_type="location_search",
            timestamp=datetime.now(),
            data={"query": "Utrecht"},
            weight=1.0
        )
    ]
    
    # Execute
    preferences = preference_tracker._extract_location_preferences(interactions)
    
    # Assert - should extract all three locations
    locations = [pref.value for pref in preferences.values()]
    assert "Amsterdam" in locations
    assert "Rotterdam" in locations
    assert "Utrecht" in locations

# ============================================================================
# PRICE PREFERENCE TESTS
# ============================================================================

def test_extract_price_preferences(preference_tracker):
    """Test extracting price preferences from interactions."""
    # Setup interactions with price data
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"price": 25},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"price": 35},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_3",
            user_id="usr_test",
            interaction_type="price_filter",
            timestamp=datetime.now(),
            data={"price_range": {"min": 20, "max": 40}},
            weight=1.0
        )
    ]
    
    # Execute
    preferences = preference_tracker._extract_price_preferences(interactions)
    
    # Assert
    assert len(preferences) > 0
    price_pref = preferences.get("price_range_preferred")
    assert price_pref is not None
    assert price_pref.preference_type == "price_range"
    assert price_pref.score > 0

def test_extract_price_preferences_insufficient_data(preference_tracker):
    """Test price preference extraction with insufficient data."""
    # Setup - only one price interaction (below minimum threshold)
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"price": 25},
            weight=1.0
        )
    ]
    
    # Execute
    preferences = preference_tracker._extract_price_preferences(interactions)
    
    # Assert - should have no preferences due to insufficient data
    assert len(preferences) == 0

# ============================================================================
# TIME PREFERENCE TESTS
# ============================================================================

def test_extract_time_preferences(preference_tracker):
    """Test extracting time preferences from interactions."""
    # Setup interactions at different times
    interactions = []
    now = datetime.now()
    
    # Add evening interactions (18-22)
    for i in range(5):
        interactions.append(InteractionRecord(
            interaction_id=f"evening_{i}",
            user_id="usr_test",
            interaction_type="search",
            timestamp=now.replace(hour=19),  # 7 PM
            data={"query": f"evening search {i}"},
            weight=1.0
        ))
    
    # Add weekend interactions
    weekend_time = now.replace(hour=14)  # 2 PM
    if weekend_time.weekday() < 5:  # If not weekend, adjust
        weekend_time += timedelta(days=(5 - weekend_time.weekday()))
    
    for i in range(3):
        interactions.append(InteractionRecord(
            interaction_id=f"weekend_{i}",
            user_id="usr_test",
            interaction_type="search",
            timestamp=weekend_time,
            data={"query": f"weekend search {i}"},
            weight=1.0
        ))
    
    # Execute
    preferences = preference_tracker._extract_time_preferences(interactions)
    
    # Assert
    assert len(preferences) > 0
    
    # Check for evening preference
    evening_pref = preferences.get("time_evening")
    if evening_pref:
        assert evening_pref.preference_type == "time"
        assert evening_pref.value == "evening"
        assert evening_pref.score > 0

# ============================================================================
# VENUE PREFERENCE TESTS
# ============================================================================

def test_extract_venue_preferences(preference_tracker):
    """Test extracting venue preferences from interactions."""
    # Setup interactions with venue data
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="venue_interest",
            timestamp=datetime.now(),
            data={"name": "Concertgebouw"},
            weight=1.5
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"venue": "Concertgebouw"},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_3",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"venue_name": "Concertgebouw"},
            weight=2.0
        )
    ]
    
    # Execute
    preferences = preference_tracker._extract_venue_preferences(interactions)
    
    # Assert
    assert len(preferences) > 0
    concertgebouw_pref = preferences.get("venue_Concertgebouw")
    assert concertgebouw_pref is not None
    assert concertgebouw_pref.preference_type == "venue"
    assert concertgebouw_pref.value == "Concertgebouw"
    assert concertgebouw_pref.score > 0

# ============================================================================
# PREFERENCE INFERENCE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_infer_preferences_comprehensive(preference_tracker, mock_users_collection, sample_interactions):
    """Test comprehensive preference inference."""
    # Setup
    preference_tracker.users = mock_users_collection
    preference_tracker.interactions["usr_test"] = sample_interactions
    
    # Execute
    profile = await preference_tracker.infer_preferences("usr_test")
    
    # Assert
    assert profile.user_id == "usr_test"
    assert profile.total_interactions == len(sample_interactions)
    assert len(profile.preferences) > 0
    assert profile.last_updated is not None

@pytest.mark.asyncio
async def test_infer_preferences_no_interactions(preference_tracker, mock_users_collection):
    """Test preference inference with no interactions."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute
    profile = await preference_tracker.infer_preferences("usr_no_interactions")
    
    # Assert
    assert profile.user_id == "usr_no_interactions"
    assert profile.total_interactions == 0
    assert len(profile.preferences) == 0

@pytest.mark.asyncio
async def test_update_user_preferences_integration(preference_tracker, mock_users_collection):
    """Test integration with user preference updates."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Add interactions that should generate preferences
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="search",
            timestamp=datetime.now(),
            data={"query": "jazz concerts Amsterdam"},
            weight=1.0
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"categories": ["music"], "location": "Amsterdam"},
            weight=2.0
        ),
        InteractionRecord(
            interaction_id="int_3",
            user_id="usr_test",
            interaction_type="venue_interest",
            timestamp=datetime.now(),
            data={"venue_name": "Concertgebouw", "location": "Amsterdam"},
            weight=1.5
        )
    ]
    
    preference_tracker.interactions["usr_test"] = interactions
    
    # Execute
    await preference_tracker._update_user_preferences("usr_test")
    
    # Assert - should call update_preferences with inferred preferences
    mock_users_collection.update_preferences.assert_called_once()
    call_args = mock_users_collection.update_preferences.call_args
    assert call_args[0][0] == "usr_test"  # user_id
    
    preferences = call_args[0][1]  # preferences dict
    assert "categories" in preferences or "city" in preferences  # Should have some preferences

# ============================================================================
# EDGE CASES AND ERROR HANDLING
# ============================================================================

@pytest.mark.asyncio
async def test_track_interaction_unknown_type(preference_tracker, mock_users_collection):
    """Test tracking interaction with unknown type."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute - unknown interaction type gets default weight
    interaction_id = await preference_tracker.track_interaction(
        user_id="usr_test",
        interaction_type="unknown_type",
        data={"some": "data"}
    )
    
    # Assert
    assert interaction_id is not None
    interaction = preference_tracker.interactions["usr_test"][0]
    assert interaction.weight == 1.0  # Default weight

def test_extract_preferences_empty_data(preference_tracker):
    """Test preference extraction with empty or invalid data."""
    # Setup interactions with empty/invalid data
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="search",
            timestamp=datetime.now(),
            data={},  # Empty data
            weight=1.0
        ),
        InteractionRecord(
            interaction_id="int_2",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"invalid": "data"},  # No relevant fields
            weight=1.0
        )
    ]
    
    # Execute all extraction methods
    category_prefs = preference_tracker._extract_category_preferences(interactions)
    location_prefs = preference_tracker._extract_location_preferences(interactions)
    price_prefs = preference_tracker._extract_price_preferences(interactions)
    venue_prefs = preference_tracker._extract_venue_preferences(interactions)
    
    # Assert - should handle gracefully without errors
    assert isinstance(category_prefs, dict)
    assert isinstance(location_prefs, dict)
    assert isinstance(price_prefs, dict)
    assert isinstance(venue_prefs, dict)

def test_preference_confidence_thresholds(preference_tracker):
    """Test that preferences below confidence threshold are filtered out."""
    # Setup interactions with low interaction counts (below threshold)
    interactions = [
        InteractionRecord(
            interaction_id="int_1",
            user_id="usr_test",
            interaction_type="event_click",
            timestamp=datetime.now(),
            data={"categories": ["music"]},
            weight=1.0
        )
        # Only one interaction - below minimum threshold
    ]
    
    # Execute
    preferences = preference_tracker._extract_category_preferences(interactions)
    
    # Assert - should have no preferences due to low confidence
    assert len(preferences) == 0

@pytest.mark.asyncio
async def test_initialize_multiple_calls(preference_tracker, mock_users_collection):
    """Test that multiple initialize calls don't cause issues."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Execute
    await preference_tracker.initialize()
    await preference_tracker.initialize()  # Second call
    
    # Assert - should only initialize once
    assert preference_tracker.initialized is True
    mock_users_collection.initialize.assert_called_once()

# ============================================================================
# PERFORMANCE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_large_interaction_volume_performance(preference_tracker, mock_users_collection):
    """Test performance with large number of interactions."""
    # Setup
    preference_tracker.users = mock_users_collection
    
    # Add many interactions
    start_time = datetime.now()
    for i in range(100):  # Large but reasonable number for testing
        await preference_tracker.track_interaction(
            user_id="usr_perf_test",
            interaction_type="search",
            data={"query": f"search query {i}"}
        )
    
    # Execute preference inference
    profile = await preference_tracker.infer_preferences("usr_perf_test")
    end_time = datetime.now()
    
    # Assert - should complete in reasonable time
    duration = (end_time - start_time).total_seconds()
    assert duration < 5.0  # Should complete within 5 seconds
    assert profile.total_interactions == 100
