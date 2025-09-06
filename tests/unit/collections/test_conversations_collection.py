"""
Tests for Conversations Collection

Test Coverage:
    - Conversation saving and retrieval
    - Semantic search functionality
    - User history retrieval
    - Message serialization and metadata
"""

import pytest
from datetime import datetime
from unittest.mock import Mock, AsyncMock

from de_onderbuik_v4.core.collections.conversations_collection import (
    ConversationsCollection, ConversationModel, Message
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
async def conversations_collection(mock_db_manager):
    """Create conversations collection with mocked dependencies."""
    manager, collection = mock_db_manager
    conversations = ConversationsCollection(manager)
    await conversations.initialize()
    return conversations, collection


@pytest.mark.asyncio
async def test_save_conversation_basic(conversations_collection):
    """Test basic conversation saving."""
    conversations, mock_collection = await conversations_collection
    
    # Setup test data
    messages = [
        {
            "timestamp": "2024-01-01T12:00:00",
            "role": "user",
            "content": "Find jazz events tonight",
            "metadata": {"query_type": "search"},
            "cost": 0.0
        },
        {
            "timestamp": "2024-01-01T12:00:30",
            "role": "assistant", 
            "content": "I found 3 jazz events tonight...",
            "metadata": {"response_type": "template"},
            "cost": 0.001
        }
    ]
    
    # Act
    conv_id = await conversations.save_conversation(
        session_id="sess_123",
        messages=messages,
        summary="User searched for jazz events",
        metadata={"user_id": "usr_123", "intent": "search"}
    )
    
    # Assert
    assert conv_id.startswith("conv_")
    
    # Verify ChromaDB interaction
    mock_collection.add.assert_called_once()
    call_args = mock_collection.add.call_args
    assert len(call_args.kwargs["ids"]) == 1
    assert len(call_args.kwargs["documents"]) == 1
    assert len(call_args.kwargs["metadatas"]) == 1
    
    # Verify metadata content
    metadata = call_args.kwargs["metadatas"][0]
    assert metadata["session_id"] == "sess_123"
    assert metadata["user_id"] == "usr_123"
    assert metadata["intent"] == "search"
    assert metadata["total_turns"] == 1  # Only user messages count as turns
    assert metadata["total_cost"] == 0.001


@pytest.mark.asyncio
async def test_save_conversation_with_datetime_objects(conversations_collection):
    """Test saving conversation with datetime objects."""
    conversations, mock_collection = await conversations_collection
    
    # Setup with datetime objects
    now = datetime.now()
    messages = [
        {
            "timestamp": now,  # datetime object, not string
            "role": "user",
            "content": "Hello",
            "metadata": {},
            "cost": 0.0
        }
    ]
    
    # Act
    conv_id = await conversations.save_conversation(
        session_id="sess_123",
        messages=messages
    )
    
    # Assert
    assert conv_id.startswith("conv_")
    mock_collection.add.assert_called_once()


@pytest.mark.asyncio
async def test_save_conversation_empty_messages(conversations_collection):
    """Test saving conversation with no messages."""
    conversations, mock_collection = await conversations_collection
    
    # Act
    conv_id = await conversations.save_conversation(
        session_id="sess_123",
        messages=[],
        summary="Empty conversation"
    )
    
    # Assert
    assert conv_id.startswith("conv_")
    
    # Verify metadata
    call_args = mock_collection.add.call_args
    metadata = call_args.kwargs["metadatas"][0]
    assert metadata["total_turns"] == 0
    assert metadata["total_cost"] == 0.0


@pytest.mark.asyncio
async def test_get_conversation_existing(conversations_collection):
    """Test retrieving existing conversation."""
    conversations, mock_collection = await conversations_collection
    
    # Setup mock response
    mock_collection.get.return_value = Mock(
        ids=["conv_123"],
        metadatas=[{
            "id": "conv_123",
            "session_id": "sess_456",
            "user_id": "usr_789",
            "started_at": "2024-01-01T12:00:00",
            "ended_at": "2024-01-01T12:05:00",
            "total_turns": 3,
            "total_cost": 0.005,
            "intent": "search",
            "outcome": "completed"
        }]
    )
    
    # Act
    conversation = await conversations.get_conversation("conv_123")
    
    # Assert
    assert conversation is not None
    assert conversation.id == "conv_123"
    assert conversation.session_id == "sess_456"
    assert conversation.user_id == "usr_789"
    assert conversation.total_turns == 3
    assert conversation.total_cost == 0.005
    assert conversation.intent == "search"
    assert conversation.outcome == "completed"
    
    # Verify ChromaDB query
    mock_collection.get.assert_called_once_with(
        ids=["conv_123"],
        include=["documents", "metadatas"]
    )


@pytest.mark.asyncio
async def test_get_conversation_not_found(conversations_collection):
    """Test retrieving non-existent conversation."""
    conversations, mock_collection = await conversations_collection
    
    # Setup empty response
    mock_collection.get.return_value = Mock(ids=[])
    
    # Act
    conversation = await conversations.get_conversation("conv_nonexistent")
    
    # Assert
    assert conversation is None


@pytest.mark.asyncio
async def test_find_similar_conversations(conversations_collection):
    """Test semantic search for similar conversations."""
    conversations, mock_collection = await conversations_collection
    
    # Setup mock search results
    mock_collection.query.return_value = Mock(
        ids=[["conv_1", "conv_2"]],
        metadatas=[[
            {
                "id": "conv_1",
                "session_id": "sess_1",
                "user_id": "usr_123",
                "started_at": "2024-01-01T12:00:00",
                "ended_at": "2024-01-01T12:05:00",
                "total_turns": 2,
                "total_cost": 0.002,
                "intent": "search"
            },
            {
                "id": "conv_2", 
                "session_id": "sess_2",
                "user_id": "usr_123",
                "started_at": "2024-01-01T13:00:00",
                "ended_at": "2024-01-01T13:03:00",
                "total_turns": 1,
                "total_cost": 0.001,
                "intent": "search"
            }
        ]],
        distances=[[0.1, 0.3]]
    )
    
    # Act
    similar = await conversations.find_similar(
        "looking for jazz concerts",
        limit=5,
        user_id="usr_123"
    )
    
    # Assert
    assert len(similar) == 2
    assert similar[0].id == "conv_1"
    assert similar[1].id == "conv_2"
    assert all(conv.user_id == "usr_123" for conv in similar)
    
    # Verify ChromaDB query
    mock_collection.query.assert_called_once_with(
        query_texts=["looking for jazz concerts"],
        n_results=5,
        where={"user_id": "usr_123"},
        include=["metadatas", "documents", "distances"]
    )


@pytest.mark.asyncio
async def test_find_similar_no_user_filter(conversations_collection):
    """Test semantic search without user filter."""
    conversations, mock_collection = await conversations_collection
    
    # Setup mock search results
    mock_collection.query.return_value = Mock(
        ids=[["conv_1"]],
        metadatas=[[{
            "id": "conv_1",
            "session_id": "sess_1",
            "started_at": "2024-01-01T12:00:00",
            "ended_at": "2024-01-01T12:05:00",
            "total_turns": 1,
            "total_cost": 0.001
        }]]
    )
    
    # Act
    similar = await conversations.find_similar("jazz events")
    
    # Assert
    assert len(similar) == 1
    
    # Verify no user filter was applied
    mock_collection.query.assert_called_once_with(
        query_texts=["jazz events"],
        n_results=5,
        where=None,
        include=["metadatas", "documents", "distances"]
    )


@pytest.mark.asyncio
async def test_find_similar_empty_results(conversations_collection):
    """Test semantic search with no results."""
    conversations, mock_collection = await conversations_collection
    
    # Setup empty results
    mock_collection.query.return_value = Mock(
        ids=[[]],
        metadatas=[[]],
        distances=[[]]
    )
    
    # Act
    similar = await conversations.find_similar("obscure query")
    
    # Assert
    assert len(similar) == 0


@pytest.mark.asyncio
async def test_get_user_history(conversations_collection):
    """Test retrieving user conversation history."""
    conversations, mock_collection = await conversations_collection
    
    # Setup mock response
    mock_collection.get.return_value = Mock(
        ids=["conv_1", "conv_2", "conv_3"],
        metadatas=[
            {
                "id": "conv_1",
                "session_id": "sess_1",
                "user_id": "usr_123",
                "started_at": "2024-01-01T12:00:00",
                "ended_at": "2024-01-01T12:05:00",
                "total_turns": 2,
                "total_cost": 0.002
            },
            {
                "id": "conv_2",
                "session_id": "sess_2", 
                "user_id": "usr_123",
                "started_at": "2024-01-01T13:00:00",
                "ended_at": "2024-01-01T13:03:00",
                "total_turns": 1,
                "total_cost": 0.001
            },
            {
                "id": "conv_3",
                "session_id": "sess_3",
                "user_id": "usr_123",
                "started_at": "2024-01-01T14:00:00",
                "ended_at": "2024-01-01T14:02:00",
                "total_turns": 1,
                "total_cost": 0.001
            }
        ]
    )
    
    # Act
    history = await conversations.get_user_history("usr_123", limit=10)
    
    # Assert
    assert len(history) == 3
    assert all(conv.user_id == "usr_123" for conv in history)
    assert history[0].id == "conv_1"
    assert history[1].id == "conv_2"
    assert history[2].id == "conv_3"
    
    # Verify ChromaDB query
    mock_collection.get.assert_called_once_with(
        where={"user_id": "usr_123"},
        limit=10,
        include=["metadatas", "documents"]
    )


@pytest.mark.asyncio
async def test_get_user_history_empty(conversations_collection):
    """Test retrieving user history with no conversations."""
    conversations, mock_collection = await conversations_collection
    
    # Setup empty response
    mock_collection.get.return_value = Mock(ids=[])
    
    # Act
    history = await conversations.get_user_history("usr_nonexistent")
    
    # Assert
    assert len(history) == 0


def test_conversation_model_to_metadata():
    """Test conversation model metadata serialization."""
    # Setup
    conversation = ConversationModel(
        id="conv_123",
        session_id="sess_456",
        user_id="usr_789",
        messages=[],
        started_at=datetime(2024, 1, 1, 12, 0, 0),
        ended_at=datetime(2024, 1, 1, 12, 5, 0),
        total_turns=2,
        total_cost=0.005,
        intent="search",
        outcome="completed",
        satisfaction_score=0.8
    )
    
    # Act
    metadata = conversation.to_metadata()
    
    # Assert
    assert metadata["id"] == "conv_123"
    assert metadata["session_id"] == "sess_456"
    assert metadata["user_id"] == "usr_789"
    assert metadata["started_at"] == "2024-01-01T12:00:00"
    assert metadata["ended_at"] == "2024-01-01T12:05:00"
    assert metadata["total_turns"] == 2
    assert metadata["total_cost"] == 0.005
    assert metadata["intent"] == "search"
    assert metadata["outcome"] == "completed"
    assert metadata["satisfaction_score"] == 0.8


def test_conversation_model_to_document():
    """Test conversation model document generation."""
    # Setup
    messages = [
        Message(
            timestamp=datetime.now(),
            role="user",
            content="Find jazz events",
            cost=0.0
        ),
        Message(
            timestamp=datetime.now(),
            role="assistant",
            content="I found 3 jazz events",
            cost=0.001
        ),
        Message(
            timestamp=datetime.now(),
            role="system",
            content="System message",
            cost=0.0
        )
    ]
    
    conversation = ConversationModel(
        id="conv_123",
        session_id="sess_456",
        messages=messages,
        summary="User searched for jazz events",
        started_at=datetime.now(),
        ended_at=datetime.now(),
        total_turns=1,
        entities={"venues": ["Paradiso", "Concertgebouw"], "genres": ["jazz"]}
    )
    
    # Act
    document = conversation.to_document()
    
    # Assert
    assert "Summary: User searched for jazz events" in document
    assert "User: Find jazz events" in document
    assert "Assistant: I found 3 jazz events" in document
    assert "System message" not in document  # System messages excluded
    assert "venues: Paradiso, Concertgebouw" in document
    assert "genres: jazz" in document


def test_message_model():
    """Test message model creation and serialization."""
    # Setup
    now = datetime.now()
    message = Message(
        timestamp=now,
        role="user",
        content="Test message",
        metadata={"query_type": "search"},
        cost=0.001
    )
    
    # Assert
    assert message.timestamp == now
    assert message.role == "user"
    assert message.content == "Test message"
    assert message.metadata["query_type"] == "search"
    assert message.cost == 0.001
