"""
Tests for ConversationManager - Stateful Multi-turn Conversation Orchestration

Purpose:
    Test suite for ConversationManager covering turn processing,
    context building, memory synthesis, and conversation flow.

Test Coverage:
    - Turn processing with context preservation
    - Context building from multiple sources
    - Memory synthesis triggering
    - Conversation history management
    - Error handling and edge cases

Navigation Guide:
    1. Setup and fixtures (lines 50-100)
    2. Turn processing tests (lines 101-200)
    3. Context building tests (lines 201-300)
    4. Memory synthesis tests (lines 301-400)
    5. History management tests (lines 401-500)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta
import uuid

from de_onderbuik_v4.core.conversation.conversation_manager import (
    ConversationManager,
    ConversationTurn,
    ConversationContext,
    ConversationResponse,
    CONVERSATION_CONFIG
)
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.profile.profile_manager import ProfileManager
from de_onderbuik_v4.core.session.session_manager import SessionManager
from de_onderbuik_v4.core.collections.conversations_collection import ConversationsCollection

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_db_manager():
    """Mock ChromaDB manager."""
    manager = Mock(spec=ChromaDBManager)
    return manager

@pytest.fixture
def mock_profile_manager():
    """Mock profile manager."""
    manager = Mock(spec=ProfileManager)
    manager.get_personalization_context = AsyncMock(return_value={
        "is_anonymous": False,
        "user_id": "usr_test_123",
        "preferences": {"language": "en", "city": "Amsterdam"},
        "history": {"recent_searches": ["jazz concerts"], "favorite_events": []}
    })
    return manager

@pytest.fixture
def mock_session_manager():
    """Mock session manager."""
    manager = Mock(spec=SessionManager)
    manager.initialize = AsyncMock()
    manager.add_turn = AsyncMock(return_value=True)
    
    # Mock sessions collection
    mock_sessions = Mock()
    mock_session = Mock()
    mock_session.context.model_dump.return_value = {"intent": "search_events"}
    mock_session.context.conversation = []
    mock_session.context.conversation_id = "conv_123"
    mock_sessions.get_session = AsyncMock(return_value=mock_session)
    manager.sessions = mock_sessions
    
    return manager

@pytest.fixture
def mock_conversations():
    """Mock conversations collection."""
    collection = Mock(spec=ConversationsCollection)
    collection.initialize = AsyncMock()
    collection.find_similar = AsyncMock(return_value=[])
    return collection

@pytest.fixture
def conversation_manager(mock_db_manager, mock_profile_manager):
    """ConversationManager instance with mocked dependencies."""
    manager = ConversationManager(mock_db_manager, mock_profile_manager)
    return manager

@pytest.fixture
def sample_conversation_context():
    """Sample conversation context."""
    return ConversationContext(
        user_id="usr_test_123",
        session_id="sess_test_456",
        current_message="What jazz events are happening tonight?",
        turn_number=1,
        user_preferences={"language": "en", "city": "Amsterdam"},
        session_state={"intent": "search_events"},
        context_tokens=150
    )

# ============================================================================
# TURN PROCESSING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_process_turn_basic(conversation_manager, mock_session_manager, mock_conversations):
    """Test basic turn processing."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Execute
    response = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Hello, what events are happening tonight?"
    )
    
    # Assert
    assert isinstance(response, ConversationResponse)
    assert response.response_text
    assert response.turn_id
    assert response.processing_time_ms > 0
    assert "turn_number" in response.metadata
    
    # Verify session interactions
    mock_session_manager.add_turn.assert_called()
    assert mock_session_manager.add_turn.call_count == 2  # User + assistant turns

@pytest.mark.asyncio
async def test_process_turn_with_metadata(conversation_manager, mock_session_manager, mock_conversations):
    """Test turn processing with metadata."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    metadata = {"source": "web_interface", "timestamp": datetime.now().isoformat()}
    
    # Execute
    response = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find jazz concerts",
        metadata=metadata
    )
    
    # Assert
    assert response.response_text
    mock_session_manager.add_turn.assert_any_call(
        "sess_test_456", "user", "Find jazz concerts", metadata
    )

@pytest.mark.asyncio
async def test_process_turn_greeting(conversation_manager, mock_session_manager, mock_conversations):
    """Test turn processing with greeting."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Execute
    response = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Hello!"
    )
    
    # Assert
    assert "hello" in response.response_text.lower()
    assert "help" in response.response_text.lower()

@pytest.mark.asyncio
async def test_process_turn_event_search(conversation_manager, mock_session_manager, mock_conversations):
    """Test turn processing for event search."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Execute
    response = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="What concerts are happening this weekend?"
    )
    
    # Assert
    assert "events" in response.response_text.lower() or "concerts" in response.response_text.lower()

@pytest.mark.asyncio
async def test_process_turn_memory_synthesis_trigger(conversation_manager, mock_session_manager, mock_conversations):
    """Test that memory synthesis is triggered after specified interval."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Mock context with turn number that triggers synthesis
    with patch.object(conversation_manager, 'build_context') as mock_build_context:
        mock_context = sample_conversation_context()
        mock_context.turn_number = CONVERSATION_CONFIG['synthesis_interval']  # Should trigger synthesis
        mock_build_context.return_value = mock_context
        
        with patch.object(conversation_manager, '_synthesize_memory') as mock_synthesize:
            # Execute
            await conversation_manager.process_turn(
                user_id="usr_test_123",
                session_id="sess_test_456",
                message="Test message"
            )
            
            # Assert
            mock_synthesize.assert_called_once()

# ============================================================================
# CONTEXT BUILDING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_build_context_basic(conversation_manager, mock_session_manager):
    """Test basic context building."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    # Execute
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find jazz events"
    )
    
    # Assert
    assert isinstance(context, ConversationContext)
    assert context.user_id == "usr_test_123"
    assert context.session_id == "sess_test_456"
    assert context.current_message == "Find jazz events"
    assert context.build_time_ms > 0

@pytest.mark.asyncio
async def test_build_context_with_session_data(conversation_manager, mock_session_manager):
    """Test context building with session data."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    # Mock session with conversation history
    mock_turn = Mock()
    mock_turn.role = "user"
    mock_turn.content = "Previous message"
    mock_turn.timestamp = datetime.now()
    mock_turn.metadata = {}
    
    mock_session = Mock()
    mock_session.context.model_dump.return_value = {"intent": "search_events"}
    mock_session.context.conversation = [mock_turn]
    mock_session.context.conversation_id = "conv_123"
    mock_session_manager.sessions.get_session.return_value = mock_session
    
    # Execute
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find more events"
    )
    
    # Assert
    assert context.session_state["intent"] == "search_events"
    assert len(context.recent_turns) == 1
    assert context.recent_turns[0].content == "Previous message"

@pytest.mark.asyncio
async def test_build_context_with_user_profile(conversation_manager, mock_session_manager, mock_profile_manager):
    """Test context building with user profile."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.profile_manager = mock_profile_manager
    
    # Execute
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events"
    )
    
    # Assert
    assert context.user_preferences["language"] == "en"
    assert context.user_preferences["city"] == "Amsterdam"
    mock_profile_manager.get_personalization_context.assert_called_once_with("sess_test_456")

@pytest.mark.asyncio
async def test_build_context_entity_extraction(conversation_manager, mock_session_manager):
    """Test entity extraction in context building."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    # Execute
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find jazz concerts in Amsterdam tonight"
    )
    
    # Assert
    assert "jazz" in context.active_entities or "concert" in context.active_entities
    assert "Amsterdam" in context.active_entities
    assert "tonight" in context.active_entities

# ============================================================================
# CONVERSATION HISTORY TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_get_conversation_history(conversation_manager, mock_conversations):
    """Test getting conversation history."""
    # Setup
    conversation_manager.conversations = mock_conversations
    
    mock_conv = Mock()
    mock_conv.id = "conv_123"
    mock_conv.summary = "User searched for jazz events"
    mock_conv.created_at = datetime.now()
    mock_conv.messages = [{"role": "user", "content": "Find jazz events"}]
    
    mock_conversations.get_user_conversations = AsyncMock(return_value=[mock_conv])
    
    # Execute
    history = await conversation_manager.get_conversation_history(
        user_id="usr_test_123",
        limit=10
    )
    
    # Assert
    assert len(history) == 1
    assert history[0]["conversation_id"] == "conv_123"
    assert history[0]["summary"] == "User searched for jazz events"
    assert "created_at" in history[0]
    assert history[0]["turn_count"] == 1

@pytest.mark.asyncio
async def test_get_conversation_history_empty(conversation_manager, mock_conversations):
    """Test getting empty conversation history."""
    # Setup
    conversation_manager.conversations = mock_conversations
    mock_conversations.get_user_conversations = AsyncMock(return_value=[])
    
    # Execute
    history = await conversation_manager.get_conversation_history(
        user_id="usr_test_123"
    )
    
    # Assert
    assert len(history) == 0

@pytest.mark.asyncio
async def test_search_conversations(conversation_manager, mock_conversations):
    """Test searching conversations."""
    # Setup
    conversation_manager.conversations = mock_conversations
    
    mock_conv = Mock()
    mock_conv.id = "conv_123"
    mock_conv.summary = "User searched for jazz concerts"
    mock_conv.created_at = datetime.now()
    
    mock_conversations.find_similar = AsyncMock(return_value=[mock_conv])
    
    # Execute
    results = await conversation_manager.search_conversations(
        user_id="usr_test_123",
        query="jazz concerts",
        limit=10
    )
    
    # Assert
    assert len(results) == 1
    assert results[0]["conversation_id"] == "conv_123"
    assert "relevance_score" in results[0]
    mock_conversations.find_similar.assert_called_once_with(
        query="jazz concerts",
        limit=10,
        user_id="usr_test_123"
    )

# ============================================================================
# CONVERSATION BRANCHING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_branch_conversation(conversation_manager, mock_session_manager):
    """Test conversation branching."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    # Mock existing session
    mock_session = Mock()
    mock_session.context.user_id = "usr_test_123"
    mock_session.context.organizer_id = None
    mock_session.context.conversation = [Mock(), Mock(), Mock()]  # 3 turns
    
    conversation_manager.sessions = Mock()
    conversation_manager.sessions.get_session = AsyncMock(return_value=mock_session)
    
    # Mock session manager methods
    mock_branch_session = Mock()
    mock_branch_session.id = "sess_branch_789"
    mock_session_manager.create_or_get_session = AsyncMock(return_value=mock_branch_session)
    
    # Execute
    branch_session_id = await conversation_manager.branch_conversation(
        session_id="sess_test_456",
        branch_point=2
    )
    
    # Assert
    assert branch_session_id == "sess_branch_789"
    mock_session_manager.create_or_get_session.assert_called_once()
    # Should have called add_turn twice (for first 2 turns)
    assert mock_session_manager.add_turn.call_count == 2

@pytest.mark.asyncio
async def test_branch_conversation_invalid_point(conversation_manager, mock_session_manager):
    """Test conversation branching with invalid branch point."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    mock_session = Mock()
    mock_session.context.conversation = [Mock(), Mock()]  # 2 turns
    
    conversation_manager.sessions = Mock()
    conversation_manager.sessions.get_session = AsyncMock(return_value=mock_session)
    
    # Execute & Assert
    with pytest.raises(ValueError, match="Invalid branch point"):
        await conversation_manager.branch_conversation(
            session_id="sess_test_456",
            branch_point=5  # Beyond available turns
        )

# ============================================================================
# PRIVATE METHOD TESTS
# ============================================================================

def test_extract_entities(conversation_manager):
    """Test entity extraction from text."""
    # Test event types
    entities = conversation_manager._extract_entities("Find jazz concerts tonight")
    assert "concert" in entities
    assert "tonight" in entities
    
    # Test locations
    entities = conversation_manager._extract_entities("Events in Amsterdam")
    assert "Amsterdam" in entities
    
    # Test multiple entities
    entities = conversation_manager._extract_entities("Jazz festival in Rotterdam this weekend")
    assert "festival" in entities
    assert "Rotterdam" in entities
    assert "weekend" in entities

def test_estimate_tokens(conversation_manager, sample_conversation_context):
    """Test token estimation."""
    # Execute
    tokens = conversation_manager._estimate_tokens(sample_conversation_context)
    
    # Assert
    assert tokens > 0
    assert isinstance(tokens, int)
    # Should be roughly 1/4 of character count
    expected_range = (10, 200)  # Reasonable range for test context
    assert expected_range[0] <= tokens <= expected_range[1]

@pytest.mark.asyncio
async def test_generate_response_patterns(conversation_manager):
    """Test response generation patterns."""
    context = ConversationContext(
        user_id="usr_test",
        session_id="sess_test",
        current_message="Hello"
    )
    
    # Test greeting response
    response = await conversation_manager._generate_response(context)
    assert "hello" in response.lower() or "hi" in response.lower()
    
    # Test events query
    context.current_message = "Find concerts"
    response = await conversation_manager._generate_response(context)
    assert "events" in response.lower() or "concerts" in response.lower()
    
    # Test thank you
    context.current_message = "Thank you"
    response = await conversation_manager._generate_response(context)
    assert "welcome" in response.lower()

# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_process_turn_initialization_error(conversation_manager):
    """Test turn processing with initialization error."""
    # Setup - force initialization to fail
    with patch.object(conversation_manager, 'initialize', side_effect=Exception("DB connection failed")):
        # Execute & Assert
        with pytest.raises(Exception):
            await conversation_manager.process_turn(
                user_id="usr_test_123",
                session_id="sess_test_456",
                message="Test message"
            )

@pytest.mark.asyncio
async def test_build_context_profile_error(conversation_manager, mock_session_manager, mock_profile_manager):
    """Test context building with profile manager error."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.profile_manager = mock_profile_manager
    
    # Make profile manager fail
    mock_profile_manager.get_personalization_context.side_effect = Exception("Profile error")
    
    # Execute - should not fail, just log warning
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Test message"
    )
    
    # Assert - context should still be built
    assert context.user_id == "usr_test_123"
    assert context.current_message == "Test message"

@pytest.mark.asyncio
async def test_search_conversations_error(conversation_manager, mock_conversations):
    """Test search conversations with error handling."""
    # Setup
    conversation_manager.conversations = mock_conversations
    mock_conversations.find_similar.side_effect = Exception("Search failed")
    
    # Execute - should return empty results instead of failing
    results = await conversation_manager.search_conversations(
        user_id="usr_test_123",
        query="test query"
    )
    
    # Assert
    assert results == []

# ============================================================================
# PERFORMANCE TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_process_turn_performance(conversation_manager, mock_session_manager, mock_conversations):
    """Test turn processing performance."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Execute
    start_time = datetime.now()
    response = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find events"
    )
    end_time = datetime.now()
    
    # Assert
    processing_time = (end_time - start_time).total_seconds() * 1000
    assert processing_time < 1000  # Should complete within 1 second
    assert response.processing_time_ms > 0
    assert response.processing_time_ms < 1000

@pytest.mark.asyncio
async def test_build_context_performance(conversation_manager, mock_session_manager):
    """Test context building performance."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    
    # Execute
    start_time = datetime.now()
    context = await conversation_manager.build_context(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Test message"
    )
    end_time = datetime.now()
    
    # Assert
    build_time = (end_time - start_time).total_seconds() * 1000
    assert build_time < 500  # Should complete within 500ms
    assert context.build_time_ms > 0

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_full_conversation_flow(conversation_manager, mock_session_manager, mock_conversations):
    """Test complete conversation flow."""
    # Setup
    conversation_manager.session_manager = mock_session_manager
    conversation_manager.conversations = mock_conversations
    
    # Execute multiple turns
    response1 = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Hello"
    )
    
    response2 = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Find jazz events"
    )
    
    response3 = await conversation_manager.process_turn(
        user_id="usr_test_123",
        session_id="sess_test_456",
        message="Thank you"
    )
    
    # Assert
    assert all(r.response_text for r in [response1, response2, response3])
    assert all(r.turn_id for r in [response1, response2, response3])
    
    # Verify session interactions (2 turns per response: user + assistant)
    assert mock_session_manager.add_turn.call_count == 6
