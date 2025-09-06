"""
Tests for ContextBuilder - Intelligent Context Assembly

Purpose:
    Test suite for ContextBuilder covering context assembly,
    relevance scoring, entity tracking, and optimization.

Test Coverage:
    - Context building from multiple sources
    - Relevance scoring algorithms
    - Entity tracking and continuity
    - Context optimization and compression
    - Error handling and edge cases
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from de_onderbuik_v4.core.conversation.context_builder import (
    ContextBuilder,
    ContextElement,
    EntityMention,
    AssembledContext,
    EntityTracker,
    CONTEXT_CONFIG
)
from de_onderbuik_v4.core.profile.profile_manager import ProfileManager
from de_onderbuik_v4.core.session.session_manager import SessionManager
from de_onderbuik_v4.core.collections.conversations_collection import ConversationsCollection

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_profile_manager():
    """Mock profile manager."""
    manager = Mock(spec=ProfileManager)
    manager.get_personalization_context = AsyncMock(return_value={
        "is_anonymous": False,
        "preferences": {
            "language": "en",
            "categories": ["music", "arts"],
            "price_range": {"min": 0, "max": 50}
        },
        "history": {
            "recent_searches": ["jazz concerts", "art exhibitions"],
            "favorite_events": ["evt_123", "evt_456"]
        }
    })
    return manager

@pytest.fixture
def mock_session_manager():
    """Mock session manager."""
    manager = Mock(spec=SessionManager)
    
    # Create mock session
    mock_session = Mock()
    mock_session.context.intent = "search_events"
    mock_session.context.search_results = ["result1", "result2"]
    mock_session.context.conversation = []
    
    # Mock sessions collection
    mock_sessions = Mock()
    mock_sessions.get_session = AsyncMock(return_value=mock_session)
    manager.sessions = mock_sessions
    return manager

@pytest.fixture
def mock_conversations():
    """Mock conversations collection."""
    collection = Mock(spec=ConversationsCollection)
    
    # Mock conversation
    mock_conv = Mock()
    mock_conv.id = "conv_123"
    mock_conv.summary = "User searched for jazz events"
    mock_conv.created_at = datetime.now() - timedelta(days=1)
    
    collection.find_similar = AsyncMock(return_value=[mock_conv])
    return collection

@pytest.fixture
def context_builder(mock_profile_manager, mock_session_manager, mock_conversations):
    """ContextBuilder instance with mocked dependencies."""
    return ContextBuilder(mock_profile_manager, mock_session_manager, mock_conversations)

@pytest.fixture
def sample_context_elements():
    """Sample context elements."""
    return [
        ContextElement(
            element_type="user_profile",
            content="User prefers jazz music",
            relevance_score=0.8,
            token_count=5,
            metadata={"source": "preferences"}
        ),
        ContextElement(
            element_type="session_state",
            content="Current topic: music events",
            relevance_score=0.9,
            token_count=4,
            metadata={"source": "intent"}
        ),
        ContextElement(
            element_type="history",
            content="Previous search for concerts",
            relevance_score=0.6,
            token_count=5,
            metadata={"source": "similar_conversation"}
        )
    ]

# ============================================================================
# CONTEXT BUILDING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_context_basic(context_builder):
    """Test basic context building."""
    # Execute
    context = await context_builder.build(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find jazz concerts"
    )
    
    # Assert
    assert isinstance(context, AssembledContext)
    assert context.total_tokens > 0
    assert context.elements_included >= 0
    assert context.build_time_ms == 0  # Will be set by caller

@pytest.mark.asyncio
async def test_build_context_with_user_data(context_builder):
    """Test context building with user profile data."""
    # Execute
    context = await context_builder.build(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert context.user_context  # Should have user context
    # Check that user preferences are included
    assert "music" in context.user_context or "arts" in context.user_context

@pytest.mark.asyncio
async def test_build_context_with_session_data(context_builder):
    """Test context building with session data."""
    # Execute
    context = await context_builder.build(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="More events please"
    )
    
    # Assert
    assert context.session_context  # Should have session context
    assert "search_events" in context.session_context

@pytest.mark.asyncio
async def test_build_context_with_history(context_builder):
    """Test context building with conversation history."""
    # Execute
    context = await context_builder.build(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Similar to before"
    )
    
    # Assert
    assert context.history_context  # Should have history context

@pytest.mark.asyncio
async def test_build_context_token_limit(context_builder):
    """Test context building with token limits."""
    # Execute with small token limit
    context = await context_builder.build(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events",
        max_tokens=100
    )
    
    # Assert
    assert context.total_tokens <= 100

# ============================================================================
# USER CONTEXT BUILDING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_user_context(context_builder):
    """Test user context building."""
    # Execute
    elements = await context_builder._build_user_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert len(elements) > 0
    # Should have preferences element
    pref_elements = [e for e in elements if e.element_type == "user_profile"]
    assert len(pref_elements) > 0

@pytest.mark.asyncio
async def test_build_user_context_no_profile_manager(mock_session_manager, mock_conversations):
    """Test user context building without profile manager."""
    # Setup
    builder = ContextBuilder(None, mock_session_manager, mock_conversations)
    
    # Execute
    elements = await builder._build_user_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert len(elements) == 0  # No profile manager, no user context

# ============================================================================
# SESSION CONTEXT BUILDING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_session_context(context_builder):
    """Test session context building."""
    # Execute
    elements = await context_builder._build_session_context(
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert len(elements) > 0
    # Should have intent element
    intent_elements = [e for e in elements if "search_events" in e.content]
    assert len(intent_elements) > 0

@pytest.mark.asyncio
async def test_build_session_context_no_session_manager(mock_profile_manager, mock_conversations):
    """Test session context building without session manager."""
    # Setup
    builder = ContextBuilder(mock_profile_manager, None, mock_conversations)
    
    # Execute
    elements = await builder._build_session_context(
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert len(elements) == 0  # No session manager, no session context

# ============================================================================
# DOMAIN CONTEXT BUILDING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_domain_context_music(context_builder):
    """Test domain context building for music events."""
    # Execute
    elements = await context_builder._build_domain_context("Find jazz concerts")
    
    # Assert
    assert len(elements) > 0
    music_elements = [e for e in elements if "music" in e.content.lower()]
    assert len(music_elements) > 0

@pytest.mark.asyncio
async def test_build_domain_context_arts(context_builder):
    """Test domain context building for arts events."""
    # Execute
    elements = await context_builder._build_domain_context("Art exhibitions in galleries")
    
    # Assert
    assert len(elements) > 0
    arts_elements = [e for e in elements if "arts" in e.content.lower()]
    assert len(arts_elements) > 0

@pytest.mark.asyncio
async def test_build_domain_context_location(context_builder):
    """Test domain context building with location."""
    # Execute
    elements = await context_builder._build_domain_context("Events in Amsterdam")
    
    # Assert
    assert len(elements) > 0
    location_elements = [e for e in elements if "netherlands" in e.content.lower()]
    assert len(location_elements) > 0

@pytest.mark.asyncio
async def test_build_domain_context_time(context_builder):
    """Test domain context building with time."""
    # Execute
    elements = await context_builder._build_domain_context("What's happening tonight?")
    
    # Assert
    assert len(elements) > 0
    time_elements = [e for e in elements if "time context" in e.content.lower()]
    assert len(time_elements) > 0

# ============================================================================
# RELEVANCE SCORING TESTS
# ============================================================================

def test_score_relevance_keyword_overlap(context_builder):
    """Test relevance scoring with keyword overlap."""
    element = ContextElement(
        element_type="user_profile",
        content="User likes jazz music",
        relevance_score=0.5,
        token_count=4
    )
    
    # Execute
    score = context_builder._score_relevance(element, "Find jazz concerts")
    
    # Assert
    assert score > 0.5  # Should be boosted due to "jazz" overlap
    assert score <= 1.0

def test_score_relevance_recency_boost(context_builder):
    """Test relevance scoring with recency boost."""
    element = ContextElement(
        element_type="history",
        content="Previous search",
        relevance_score=0.5,
        token_count=2,
        timestamp=datetime.now() - timedelta(minutes=30)  # Recent
    )
    
    # Execute
    score = context_builder._score_relevance(element, "Find events")
    
    # Assert
    assert score > 0.5  # Should be boosted for recency

def test_score_relevance_type_boost(context_builder):
    """Test relevance scoring with element type boost."""
    session_element = ContextElement(
        element_type="session_state",
        content="Current session info",
        relevance_score=0.5,
        token_count=3
    )
    
    user_element = ContextElement(
        element_type="user_profile",
        content="User profile info",
        relevance_score=0.5,
        token_count=3
    )
    
    # Execute
    session_score = context_builder._score_relevance(session_element, "test")
    user_score = context_builder._score_relevance(user_element, "test")
    
    # Assert
    assert session_score > user_score  # Session state has higher boost

# ============================================================================
# ELEMENT SELECTION TESTS
# ============================================================================

def test_select_elements_within_budget(context_builder, sample_context_elements):
    """Test element selection within token budget."""
    # Execute
    selected = context_builder._select_elements(sample_context_elements, max_tokens=10)
    
    # Assert
    total_tokens = sum(e.token_count for e in selected)
    assert total_tokens <= 10
    assert len(selected) > 0

def test_select_elements_relevance_threshold(context_builder):
    """Test element selection with relevance threshold."""
    # Create elements with varying relevance
    elements = [
        ContextElement(
            element_type="user_profile",
            content="High relevance",
            relevance_score=0.8,
            token_count=2
        ),
        ContextElement(
            element_type="user_profile", 
            content="Low relevance",
            relevance_score=0.1,  # Below threshold
            token_count=2
        )
    ]
    
    # Execute
    selected = context_builder._select_elements(elements, max_tokens=100)
    
    # Assert
    assert len(selected) == 1  # Only high relevance element
    assert selected[0].relevance_score == 0.8

def test_select_elements_sorted_by_relevance(context_builder, sample_context_elements):
    """Test that elements are selected by relevance order."""
    # Execute
    selected = context_builder._select_elements(sample_context_elements, max_tokens=100)
    
    # Assert
    # Should be sorted by relevance (descending)
    for i in range(len(selected) - 1):
        assert selected[i].relevance_score >= selected[i + 1].relevance_score

# ============================================================================
# CONTEXT ASSEMBLY TESTS
# ============================================================================

def test_assemble_context(context_builder, sample_context_elements):
    """Test context assembly from elements."""
    # Execute
    assembled = context_builder._assemble_context(sample_context_elements)
    
    # Assert
    assert isinstance(assembled, AssembledContext)
    assert assembled.user_context
    assert assembled.session_context
    assert assembled.total_tokens > 0
    assert assembled.elements_included == len(sample_context_elements)

def test_assemble_context_empty_elements(context_builder):
    """Test context assembly with empty elements."""
    # Execute
    assembled = context_builder._assemble_context([])
    
    # Assert
    assert assembled.user_context == ""
    assert assembled.session_context == ""
    assert assembled.conversation_history == ""
    assert assembled.domain_context == ""
    assert assembled.total_tokens == 0

# ============================================================================
# ENTITY TRACKER TESTS
# ============================================================================

def test_entity_tracker_extract_entities():
    """Test entity extraction."""
    tracker = EntityTracker()
    
    # Execute
    entities = tracker._extract_entities("Find jazz concerts in Amsterdam tonight")
    
    # Assert
    assert len(entities) > 0
    entity_names = [e[0] for e in entities]
    assert "concert" in entity_names
    assert "Amsterdam" in entity_names
    assert "tonight" in entity_names

def test_entity_tracker_track_entities():
    """Test entity tracking across turns."""
    tracker = EntityTracker()
    mock_context = Mock()
    
    # Execute
    active_entities = tracker.track_entities("Jazz concerts in Amsterdam", mock_context)
    
    # Assert
    assert len(active_entities) > 0
    # Check that entities are properly tracked
    entity_names = [e.entity for e in active_entities]
    assert any("concert" in name.lower() for name in entity_names)

def test_entity_tracker_cleanup_old_entities():
    """Test cleanup of old entities."""
    tracker = EntityTracker()
    
    # Add old entity
    old_entity = EntityMention(
        entity="old_entity",
        entity_type="test",
        mention_count=1,
        last_mentioned=datetime.now() - timedelta(hours=2),  # Old
        context="old context"
    )
    tracker.entity_memory["old_entity"] = old_entity
    
    # Execute - track new entities (triggers cleanup)
    mock_context = Mock()
    active = tracker.track_entities("new content", mock_context)
    
    # Assert - old entity should be cleaned up
    assert "old_entity" not in tracker.entity_memory

# ============================================================================
# PREFERENCE FORMATTING TESTS
# ============================================================================

def test_format_preferences_complete(context_builder):
    """Test formatting complete preferences."""
    preferences = {
        "language": "en",
        "categories": ["music", "arts"],
        "price_range": {"min": 0, "max": 50}
    }
    
    # Execute
    formatted = context_builder._format_preferences(preferences)
    
    # Assert
    assert "prefers en language" in formatted
    assert "interested in music, arts" in formatted
    assert "budget range €0-50" in formatted

def test_format_preferences_partial(context_builder):
    """Test formatting partial preferences."""
    preferences = {
        "language": "nl"
    }
    
    # Execute
    formatted = context_builder._format_preferences(preferences)
    
    # Assert
    assert "prefers nl language" in formatted
    assert formatted.count(";") == 0  # Only one preference

def test_format_preferences_empty(context_builder):
    """Test formatting empty preferences."""
    preferences = {}
    
    # Execute
    formatted = context_builder._format_preferences(preferences)
    
    # Assert
    assert formatted == "no specific preferences"

# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_user_context_error(context_builder, mock_profile_manager):
    """Test user context building with profile manager error."""
    # Setup
    mock_profile_manager.get_personalization_context.side_effect = Exception("Profile error")
    
    # Execute - should not raise, just return empty elements
    elements = await context_builder._build_user_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="test"
    )
    
    # Assert
    assert len(elements) == 0

@pytest.mark.asyncio
async def test_build_session_context_error(context_builder, mock_session_manager):
    """Test session context building with session manager error."""
    # Setup
    mock_session_manager.sessions.get_session.side_effect = Exception("Session error")
    
    # Execute - should not raise, just return empty elements
    elements = await context_builder._build_session_context(
        session_id="sess_test_456",
        message="test"
    )
    
    # Assert
    assert len(elements) == 0

@pytest.mark.asyncio
async def test_build_history_context_error(context_builder, mock_conversations):
    """Test history context building with conversations error."""
    # Setup
    mock_conversations.find_similar.side_effect = Exception("Search error")
    
    # Execute - should not raise, just return empty elements
    elements = await context_builder._build_history_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="test"
    )
    
    # Assert
    assert len(elements) == 0
