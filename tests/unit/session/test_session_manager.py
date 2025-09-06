"""
Tests for Session Manager

Test Coverage:
    - Session lifecycle management
    - Context accumulation and building
    - Conversation tracking and persistence
    - Integration with collections
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from de_onderbuik_v4.core.session.session_manager import SessionManager
from de_onderbuik_v4.core.collections.sessions_collection import SessionModel, SessionContext
from de_onderbuik_v4.core.models.user_model import UserModel, UserPreferences
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager


@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    return Mock(spec=ChromaDBManager)


@pytest.fixture
def mock_collections():
    """Create mock collections."""
    sessions = AsyncMock()
    conversations = AsyncMock()
    users = AsyncMock()
    return sessions, conversations, users


@pytest.fixture
def session_manager(mock_db_manager, mock_collections):
    """Create session manager with mocked dependencies."""
    manager = SessionManager(mock_db_manager, enable_cleanup=False)  # Disable cleanup in tests
    
    # Replace collections with mocks
    sessions, conversations, users = mock_collections
    manager.sessions = sessions
    manager.conversations = conversations
    manager.users = users
    manager.initialized = True
    
    return manager, sessions, conversations, users


@pytest.mark.asyncio
async def test_initialize(mock_db_manager):
    """Test session manager initialization."""
    manager = SessionManager(mock_db_manager)
    
    with patch.object(manager.sessions, 'initialize') as mock_sessions_init, \
         patch.object(manager.conversations, 'initialize') as mock_conv_init, \
         patch.object(manager.users, 'initialize') as mock_users_init:
        
        # Act
        await manager.initialize()
        
        # Assert
        assert manager.initialized is True
        mock_sessions_init.assert_called_once()
        mock_conv_init.assert_called_once()
        mock_users_init.assert_called_once()


@pytest.mark.asyncio
async def test_create_new_session(session_manager):
    """Test creating new session."""
    manager, sessions, conversations, users = session_manager

    # Setup - no existing user
    users.get_user.return_value = None
    
    # Setup mock session creation
    new_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.create_session.return_value = new_session

    # Act
    session = await manager.create_or_get_session(
        user_id="usr_456"
    )

    # Assert
    assert session.id == "sess_123"
    assert session.context.user_id == "usr_456"

    # Verify session creation was called with empty context (no user found)
    sessions.create_session.assert_called_once_with(
        user_id="usr_456",
        organizer_id=None,
        context={}
    )


@pytest.mark.asyncio
async def test_create_session_with_user_preferences(session_manager):
    """Test creating session with user preferences loaded."""
    manager, sessions, conversations, users = session_manager
    
    # Setup user with preferences
    user = UserModel(
        id="usr_456",
        preferences=UserPreferences(
            language="nl",
            city="Amsterdam"
        )
    )
    users.get_user.return_value = user
    
    new_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.create_session.return_value = new_session
    
    # Act
    session = await manager.create_or_get_session(user_id="usr_456")
    
    # Assert
    sessions.create_session.assert_called_once()
    call_args = sessions.create_session.call_args
    context = call_args.kwargs["context"]
    assert context["language"] == "nl"
    assert context["location"] == "Amsterdam"


@pytest.mark.asyncio
async def test_get_existing_session(session_manager):
    """Test retrieving existing session."""
    manager, sessions, conversations, users = session_manager
    
    # Setup existing session
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Act
    session = await manager.create_or_get_session(session_id="sess_123")
    
    # Assert
    assert session.id == "sess_123"
    
    # Verify TTL was extended
    sessions.update_context.assert_called_once()
    
    # Verify no new session was created
    sessions.create_session.assert_not_called()


@pytest.mark.asyncio
async def test_get_expired_session_creates_new(session_manager):
    """Test that expired session results in new session creation."""
    manager, sessions, conversations, users = session_manager
    
    # Setup - existing session returns None (expired)
    sessions.get_session.return_value = None
    
    new_session = SessionModel(
        id="sess_456",
        context=SessionContext(user_id="usr_123"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.create_session.return_value = new_session
    
    # Act
    session = await manager.create_or_get_session(
        session_id="sess_expired",
        user_id="usr_123"
    )
    
    # Assert
    assert session.id == "sess_456"  # New session created
    sessions.create_session.assert_called_once()


@pytest.mark.asyncio
async def test_add_turn(session_manager):
    """Test adding conversation turn."""
    manager, sessions, conversations, users = session_manager
    
    # Setup
    sessions.add_conversation_turn.return_value = True
    
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Act
    success = await manager.add_turn(
        "sess_123",
        "user",
        "Find jazz events tonight",
        {"query_type": "search"}
    )
    
    # Assert
    assert success is True
    
    # Verify conversation turn was added
    sessions.add_conversation_turn.assert_called_once_with(
        "sess_123",
        "user", 
        "Find jazz events tonight",
        {"query_type": "search"}
    )
    
    # Verify user search history was updated
    users.add_search_history.assert_called_once_with(
        "usr_456",
        "Find jazz events tonight"
    )


@pytest.mark.asyncio
async def test_add_turn_assistant_message(session_manager):
    """Test adding assistant turn doesn't update search history."""
    manager, sessions, conversations, users = session_manager
    
    # Setup
    sessions.add_conversation_turn.return_value = True
    
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Act
    success = await manager.add_turn(
        "sess_123",
        "assistant",
        "I found 3 jazz events..."
    )
    
    # Assert
    assert success is True
    
    # Verify user search history was updated with None (no query)
    users.add_search_history.assert_called_once_with("usr_456", None)


@pytest.mark.asyncio
async def test_update_context(session_manager):
    """Test updating session context."""
    manager, sessions, conversations, users = session_manager
    
    # Setup
    sessions.update_context.return_value = True
    
    # Act
    success = await manager.update_context(
        "sess_123",
        {"current_query": "jazz events", "intent": "search"}
    )
    
    # Assert
    assert success is True
    sessions.update_context.assert_called_once_with(
        "sess_123",
        {"current_query": "jazz events", "intent": "search"}
    )


@pytest.mark.asyncio
async def test_get_full_context_basic(session_manager):
    """Test building full context for session."""
    manager, sessions, conversations, users = session_manager
    
    # Setup session with conversation
    from de_onderbuik_v4.core.collections.sessions_collection import ConversationTurn
    
    session_context = SessionContext(
        user_id="usr_456",
        current_query="jazz events",
        conversation=[
            ConversationTurn(
                timestamp=datetime.now(),
                role="user",
                content="Find jazz events"
            ),
            ConversationTurn(
                timestamp=datetime.now(),
                role="assistant", 
                content="I found 3 events"
            )
        ]
    )
    
    existing_session = SessionModel(
        id="sess_123",
        context=session_context,
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Act
    context = await manager.get_full_context("sess_123")
    
    # Assert
    assert "session" in context
    assert "conversation" in context
    assert len(context["conversation"]) == 2
    assert context["conversation"][0]["role"] == "user"
    assert context["conversation"][0]["content"] == "Find jazz events"


@pytest.mark.asyncio
async def test_get_full_context_with_user_data(session_manager):
    """Test building context with user data."""
    manager, sessions, conversations, users = session_manager
    
    # Setup session
    session_context = SessionContext(
        user_id="usr_456",
        current_query="jazz events"
    )
    existing_session = SessionModel(
        id="sess_123",
        context=session_context,
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Setup user data
    user = UserModel(
        id="usr_456",
        preferences=UserPreferences(language="nl", city="Amsterdam"),
        search_history=["rock concerts", "jazz events", "classical music"],
        favorite_events=["evt_1", "evt_2", "evt_3", "evt_4", "evt_5", "evt_6"]
    )
    users.get_user.return_value = user
    
    # Act
    context = await manager.get_full_context("sess_123")
    
    # Assert
    assert "user" in context
    assert context["user"]["preferences"]["language"] == "nl"
    assert len(context["user"]["history"]) == 3  # Last 5 searches
    assert len(context["user"]["favorites"]) == 5  # Last 5 favorites


@pytest.mark.asyncio
async def test_get_full_context_with_similar_conversations(session_manager):
    """Test building context with similar conversations."""
    manager, sessions, conversations, users = session_manager
    
    # Setup session
    session_context = SessionContext(
        user_id="usr_456",
        current_query="jazz events tonight"
    )
    existing_session = SessionModel(
        id="sess_123",
        context=session_context,
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Setup similar conversations
    from de_onderbuik_v4.core.collections.conversations_collection import ConversationModel
    similar_convs = [
        ConversationModel(
            id="conv_1",
            session_id="sess_old",
            messages=[],
            summary="Previous jazz search",
            started_at=datetime.now(),
            ended_at=datetime.now(),
            total_turns=1
        )
    ]
    conversations.find_similar.return_value = similar_convs
    
    # Act
    context = await manager.get_full_context("sess_123")
    
    # Assert
    assert "similar_conversations" in context
    assert len(context["similar_conversations"]) == 1
    assert context["similar_conversations"][0]["id"] == "conv_1"
    assert context["similar_conversations"][0]["summary"] == "Previous jazz search"
    
    # Verify similar search was called
    conversations.find_similar.assert_called_once_with(
        "jazz events tonight",
        limit=3,
        user_id="usr_456"
    )


@pytest.mark.asyncio
async def test_get_full_context_nonexistent_session(session_manager):
    """Test building context for non-existent session."""
    manager, sessions, conversations, users = session_manager
    
    # Setup - session not found
    sessions.get_session.return_value = None
    
    # Act
    context = await manager.get_full_context("sess_nonexistent")
    
    # Assert
    assert context == {}


@pytest.mark.asyncio
async def test_end_session_with_conversation_save(session_manager):
    """Test ending session and saving conversation."""
    manager, sessions, conversations, users = session_manager
    
    # Setup session with conversation
    from de_onderbuik_v4.core.collections.sessions_collection import ConversationTurn
    
    session_context = SessionContext(
        user_id="usr_456",
        current_query="jazz events",
        intent="search",
        total_cost=0.005,
        conversation=[
            ConversationTurn(
                timestamp=datetime.now(),
                role="user",
                content="Find jazz events",
                metadata={"query_type": "search"}
            )
        ]
    )
    
    existing_session = SessionModel(
        id="sess_123",
        context=session_context,
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    conversations.save_conversation.return_value = "conv_456"
    
    # Act
    conv_id = await manager.end_session("sess_123", save_conversation=True)
    
    # Assert
    assert conv_id == "conv_456"
    
    # Verify conversation was saved
    conversations.save_conversation.assert_called_once()
    call_args = conversations.save_conversation.call_args
    assert call_args.kwargs["session_id"] == "sess_123"
    assert len(call_args.kwargs["messages"]) == 1
    assert "Intent: search" in call_args.kwargs["summary"]
    
    # Verify session was expired
    sessions.expire_session.assert_called_once_with("sess_123")


@pytest.mark.asyncio
async def test_end_session_without_conversation_save(session_manager):
    """Test ending session without saving conversation."""
    manager, sessions, conversations, users = session_manager
    
    # Setup session
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_456"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    sessions.get_session.return_value = existing_session
    
    # Act
    conv_id = await manager.end_session("sess_123", save_conversation=False)
    
    # Assert
    assert conv_id is None
    
    # Verify conversation was not saved
    conversations.save_conversation.assert_not_called()
    
    # Verify session was expired
    sessions.expire_session.assert_called_once_with("sess_123")


@pytest.mark.asyncio
async def test_end_session_nonexistent(session_manager):
    """Test ending non-existent session."""
    manager, sessions, conversations, users = session_manager
    
    # Setup - session not found
    sessions.get_session.return_value = None
    
    # Act
    conv_id = await manager.end_session("sess_nonexistent")
    
    # Assert
    assert conv_id is None
    sessions.expire_session.assert_not_called()


def test_generate_summary():
    """Test conversation summary generation."""
    from de_onderbuik_v4.core.session.session_manager import SessionManager
    from de_onderbuik_v4.core.collections.sessions_collection import SessionContext
    
    manager = SessionManager(Mock())
    
    # Test with full context
    context = SessionContext(
        intent="search",
        current_query="jazz events tonight",
        search_results=["evt_1", "evt_2", "evt_3"],
        current_event_id="evt_123"
    )
    
    summary = manager._generate_summary(context)
    
    expected_parts = [
        "Intent: search",
        "Query: jazz events tonight", 
        "Found 3 results",
        "Working on event: evt_123"
    ]
    
    for part in expected_parts:
        assert part in summary


def test_generate_summary_empty_context():
    """Test summary generation with empty context."""
    from de_onderbuik_v4.core.session.session_manager import SessionManager
    from de_onderbuik_v4.core.collections.sessions_collection import SessionContext
    
    manager = SessionManager(Mock())
    context = SessionContext()
    
    summary = manager._generate_summary(context)
    
    assert summary == "General conversation"
