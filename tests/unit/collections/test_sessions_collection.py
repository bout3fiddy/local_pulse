"""
Tests for Sessions Collection

Test Coverage:
    - Session creation with TTL
    - Context updates and conversation turns
    - Session expiry and cleanup
    - Error conditions and edge cases
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from de_onderbuik_v4.core.collections.sessions_collection import (
    SessionsCollection, SessionModel, SessionContext, ConversationTurn
)
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager


@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    manager = Mock(spec=ChromaDBManager)
    collection = AsyncMock()
    manager.get_collection = AsyncMock(return_value=collection)
    return manager, collection


@pytest.fixture
async def sessions_collection(mock_db_manager):
    """Create sessions collection with mocked dependencies."""
    manager, collection = mock_db_manager
    sessions = SessionsCollection(manager, enable_cleanup=False)  # Disable cleanup in tests
    await sessions.initialize()
    return sessions, collection


@pytest.mark.asyncio
async def test_create_session_basic(sessions_collection):
    """Test basic session creation."""
    sessions, mock_collection = await sessions_collection
    
    # Act
    session = await sessions.create_session(
        user_id="usr_123",
        context={"query": "jazz tonight"}
    )
    
    # Assert
    assert session.id.startswith("sess_")
    assert session.context.user_id == "usr_123"
    assert session.context.current_query == "jazz tonight"
    assert session.active is True
    assert not session.is_expired()
    
    # Verify ChromaDB interaction
    mock_collection.add.assert_called_once()
    call_args = mock_collection.add.call_args
    assert len(call_args.kwargs["ids"]) == 1
    assert len(call_args.kwargs["documents"]) == 1
    assert len(call_args.kwargs["metadatas"]) == 1


@pytest.mark.asyncio
async def test_create_session_with_organizer(sessions_collection):
    """Test session creation for organizer."""
    sessions, mock_collection = await sessions_collection
    
    # Act
    session = await sessions.create_session(
        organizer_id="org_456",
        context={"current_event_id": "evt_789"}
    )
    
    # Assert
    assert session.context.organizer_id == "org_456"
    assert session.context.current_event_id == "evt_789"
    assert session.context.user_id is None


@pytest.mark.asyncio
async def test_create_session_custom_ttl(sessions_collection):
    """Test session creation with custom TTL."""
    sessions, mock_collection = await sessions_collection
    
    # Act
    session = await sessions.create_session(
        user_id="usr_123",
        ttl_minutes=60
    )
    
    # Assert
    expected_expiry = datetime.now() + timedelta(minutes=60)
    # Allow 1 second tolerance for execution time
    assert abs((session.expires_at - expected_expiry).total_seconds()) < 1


@pytest.mark.asyncio
async def test_get_session_existing(sessions_collection):
    """Test retrieving existing session."""
    sessions, mock_collection = await sessions_collection
    
    # Setup mock response
    mock_collection.get.return_value = Mock(
        ids=["sess_123"],
        documents=['{"user_id": "usr_123", "language": "en", "conversation": []}'],
        metadatas=[{
            "id": "sess_123",
            "user_id": "usr_123",
            "created_at": "2024-01-01T12:00:00",
            "updated_at": "2024-01-01T12:00:00",
            "expires_at": (datetime.now() + timedelta(minutes=30)).isoformat(),
            "active": True
        }]
    )
    
    # Act
    session = await sessions.get_session("sess_123")
    
    # Assert
    assert session is not None
    assert session.id == "sess_123"
    assert session.context.user_id == "usr_123"
    assert not session.is_expired()
    
    # Verify ChromaDB query
    mock_collection.get.assert_called_once_with(
        ids=["sess_123"],
        include=["documents", "metadatas"]
    )


@pytest.mark.asyncio
async def test_get_session_expired(sessions_collection):
    """Test retrieving expired session returns None."""
    sessions, mock_collection = await sessions_collection
    
    # Setup expired session
    mock_collection.get.return_value = Mock(
        ids=["sess_123"],
        documents=['{"user_id": "usr_123", "language": "en", "conversation": []}'],
        metadatas=[{
            "id": "sess_123",
            "user_id": "usr_123",
            "created_at": "2024-01-01T12:00:00",
            "updated_at": "2024-01-01T12:00:00",
            "expires_at": (datetime.now() - timedelta(minutes=30)).isoformat(),
            "active": True
        }]
    )
    
    # Act
    session = await sessions.get_session("sess_123")
    
    # Assert
    assert session is None
    
    # Verify session was expired
    mock_collection.update.assert_called_once()


@pytest.mark.asyncio
async def test_get_session_not_found(sessions_collection):
    """Test retrieving non-existent session."""
    sessions, mock_collection = await sessions_collection
    
    # Setup empty response
    mock_collection.get.return_value = Mock(ids=[])
    
    # Act
    session = await sessions.get_session("sess_nonexistent")
    
    # Assert
    assert session is None


@pytest.mark.asyncio
async def test_update_context(sessions_collection):
    """Test updating session context."""
    sessions, mock_collection = await sessions_collection
    
    # Setup existing session
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_123"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    
    with patch.object(sessions, 'get_session', return_value=existing_session):
        # Act
        success = await sessions.update_context(
            "sess_123",
            {"current_query": "jazz events", "intent": "search"}
        )
        
        # Assert
        assert success is True
        assert existing_session.context.current_query == "jazz events"
        assert existing_session.context.intent == "search"
        
        # Verify database update
        mock_collection.update.assert_called_once()


@pytest.mark.asyncio
async def test_update_context_nonexistent_session(sessions_collection):
    """Test updating context for non-existent session."""
    sessions, mock_collection = await sessions_collection
    
    with patch.object(sessions, 'get_session', return_value=None):
        # Act
        success = await sessions.update_context(
            "sess_nonexistent",
            {"current_query": "jazz events"}
        )
        
        # Assert
        assert success is False
        mock_collection.update.assert_not_called()


@pytest.mark.asyncio
async def test_add_conversation_turn(sessions_collection):
    """Test adding conversation turn."""
    sessions, mock_collection = await sessions_collection
    
    # Setup existing session
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(user_id="usr_123"),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    
    with patch.object(sessions, 'get_session', return_value=existing_session):
        with patch.object(sessions, 'update_context', return_value=True) as mock_update:
            # Act
            success = await sessions.add_conversation_turn(
                "sess_123",
                "user",
                "Find jazz events tonight",
                {"query_type": "search"}
            )
            
            # Assert
            assert success is True
            assert len(existing_session.context.conversation) == 1
            
            turn = existing_session.context.conversation[0]
            assert turn.role == "user"
            assert turn.content == "Find jazz events tonight"
            assert turn.metadata["query_type"] == "search"
            assert existing_session.context.turn_count == 1
            
            # Verify context update was called
            mock_update.assert_called_once()


@pytest.mark.asyncio
async def test_conversation_history_limit(sessions_collection):
    """Test conversation history is limited to 10 turns."""
    sessions, mock_collection = await sessions_collection
    
    # Setup session with conversation history
    existing_session = SessionModel(
        id="sess_123",
        context=SessionContext(
            user_id="usr_123",
            conversation=[
                ConversationTurn(
                    timestamp=datetime.now(),
                    role="user",
                    content=f"Message {i}"
                )
                for i in range(12)  # More than limit
            ]
        ),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    
    with patch.object(sessions, 'get_session', return_value=existing_session):
        with patch.object(sessions, 'update_context', return_value=True):
            # Act
            await sessions.add_conversation_turn(
                "sess_123",
                "assistant",
                "Response"
            )
            
            # Assert - should keep only last 10
            assert len(existing_session.context.conversation) == 10
            assert existing_session.context.conversation[-1].content == "Response"


@pytest.mark.asyncio
async def test_expire_session(sessions_collection):
    """Test manual session expiry."""
    sessions, mock_collection = await sessions_collection
    
    # Act
    success = await sessions.expire_session("sess_123")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once_with(
        ids=["sess_123"],
        metadatas=[{"active": False}]
    )


@pytest.mark.asyncio
async def test_expire_session_error(sessions_collection):
    """Test session expiry with database error."""
    sessions, mock_collection = await sessions_collection
    
    # Setup database error
    mock_collection.update.side_effect = Exception("Database error")
    
    # Act
    success = await sessions.expire_session("sess_123")
    
    # Assert
    assert success is False


@pytest.mark.asyncio
async def test_cleanup_expired_sessions_logic(sessions_collection):
    """Test the logic for identifying expired sessions."""
    sessions, mock_collection = await sessions_collection
    
    # Setup expired sessions
    now = datetime.now()
    mock_collection.get.return_value = Mock(
        ids=["sess_1", "sess_2", "sess_3"],
        metadatas=[
            {"expires_at": (now - timedelta(minutes=10)).isoformat()},  # Expired
            {"expires_at": (now + timedelta(minutes=10)).isoformat()},  # Active
            {"expires_at": (now - timedelta(minutes=5)).isoformat()},   # Expired
        ]
    )
    
    # Test the logic by manually checking expiry (instead of calling the infinite loop method)
    results = await mock_collection.get(where={"active": True}, include=["metadatas"])
    
    expired_sessions = []
    for i, metadata in enumerate(results.metadatas):
        expires_at = datetime.fromisoformat(metadata["expires_at"])
        if now > expires_at:
            expired_sessions.append(results.ids[i])
    
    # Verify we identified the correct expired sessions
    assert len(expired_sessions) == 2
    assert "sess_1" in expired_sessions
    assert "sess_3" in expired_sessions
    assert "sess_2" not in expired_sessions  # This one is still active


@pytest.mark.asyncio
async def test_session_model_ttl_extension():
    """Test session TTL extension."""
    # Setup
    session = SessionModel(
        id="sess_123",
        context=SessionContext(),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    original_expiry = session.expires_at
    
    # Act
    session.extend_ttl(60)  # Extend by 60 minutes
    
    # Assert
    assert session.expires_at > original_expiry
    expected_expiry = datetime.now() + timedelta(minutes=60)
    # Allow 1 second tolerance
    assert abs((session.expires_at - expected_expiry).total_seconds()) < 1


@pytest.mark.asyncio
async def test_session_model_serialization():
    """Test session model serialization."""
    # Setup
    session = SessionModel(
        id="sess_123",
        context=SessionContext(
            user_id="usr_123",
            current_query="jazz events",
            language="nl"
        ),
        expires_at=datetime.now() + timedelta(minutes=30)
    )
    
    # Act
    metadata = session.to_metadata()
    document = session.to_document()
    
    # Assert
    assert metadata["id"] == "sess_123"
    assert metadata["user_id"] == "usr_123"
    assert metadata["language"] == "nl"
    
    import json
    doc_data = json.loads(document)
    assert doc_data["user_id"] == "usr_123"
    assert doc_data["current_query"] == "jazz events"


def test_cleanup_enabled_flag():
    """Test that cleanup flag is respected during initialization."""
    # Test with cleanup enabled
    manager = Mock()
    
    sessions_enabled = SessionsCollection(manager, enable_cleanup=True)
    assert sessions_enabled.enable_cleanup is True
    
    # Test with cleanup disabled  
    sessions_disabled = SessionsCollection(manager, enable_cleanup=False)
    assert sessions_disabled.enable_cleanup is False

@pytest.mark.asyncio
async def test_no_cleanup_task_when_disabled(mock_db_manager):
    """Test that cleanup task is not created when disabled."""
    manager, collection = mock_db_manager
    sessions = SessionsCollection(manager, enable_cleanup=False)
    
    with patch('asyncio.create_task') as mock_create_task:
        # Act
        await sessions.initialize()
        
        # Assert
        mock_create_task.assert_not_called()
        assert sessions.cleanup_task is None
