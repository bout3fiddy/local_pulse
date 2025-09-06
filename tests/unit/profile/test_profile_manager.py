"""
Tests for ProfileManager - User Profile Orchestration

Purpose:
    Test suite for ProfileManager covering profile creation,
    session management, preference updates, and personalization context.

Test Coverage:
    - Profile creation and retrieval
    - Session-based user identification
    - Preference management
    - Interaction tracking
    - Data export and deletion
    - Error handling

Navigation Guide:
    1. Setup and fixtures (lines 50-100)
    2. Profile CRUD tests (lines 101-200)
    3. Session management tests (lines 201-300)
    4. Preference tests (lines 301-400)
    5. Personalization tests (lines 401-500)
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta
import uuid

from de_onderbuik_v4.core.profile.profile_manager import ProfileManager, SessionData, UserContext
from de_onderbuik_v4.core.models.user_model import UserModel, UserPreferences
from de_onderbuik_v4.core.collections.users_collection import UsersCollection

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_db_manager():
    """Mock ChromaDB manager."""
    manager = Mock()
    manager.get_collection = AsyncMock()
    return manager

@pytest.fixture
def mock_users_collection():
    """Mock users collection."""
    collection = Mock(spec=UsersCollection)
    collection.initialize = AsyncMock()
    collection.create_user = AsyncMock()
    collection.get_user = AsyncMock()
    collection.get_user_by_email = AsyncMock()
    collection.update_user = AsyncMock()
    collection.update_preferences = AsyncMock()
    collection.add_search_history = AsyncMock()
    collection.add_favorite_event = AsyncMock()
    collection.add_favorite_venue = AsyncMock()
    collection.delete_user = AsyncMock()
    return collection

@pytest.fixture
def profile_manager(mock_db_manager):
    """ProfileManager instance with mocked dependencies."""
    manager = ProfileManager(mock_db_manager)
    return manager

@pytest.fixture
def sample_user():
    """Sample user model."""
    preferences = UserPreferences(
        language="en",
        city="Amsterdam",
        categories=["music", "arts"]
    )
    return UserModel(
        id="usr_test_123",
        email="test@example.com",
        display_name="Test User",
        preferences=preferences
    )

@pytest.fixture
def sample_session_data():
    """Sample session data."""
    return SessionData(
        session_id="session_test_456",
        user_id="usr_test_123",
        created_at=datetime.now(),
        last_activity=datetime.now(),
        ip_address="127.0.0.1",
        user_agent="TestAgent/1.0"
    )

# ============================================================================
# PROFILE CRUD TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_create_or_get_profile_new_user(profile_manager, mock_users_collection, sample_user):
    """Test creating new user profile."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user_by_email.return_value = None
    mock_users_collection.create_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.create_or_get_profile(
        session_id="session_new",
        email="new@example.com",
        name="New User",
        language="nl"
    )
    
    # Assert
    assert result.id == "usr_test_123"
    assert result.email == "test@example.com"
    mock_users_collection.create_user.assert_called_once()
    assert "session_new" in profile_manager.sessions
    assert profile_manager.sessions["session_new"].user_id == "usr_test_123"

@pytest.mark.asyncio
async def test_create_or_get_profile_existing_user(profile_manager, mock_users_collection, sample_user):
    """Test getting existing user profile."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user_by_email.return_value = sample_user
    
    # Execute
    result = await profile_manager.create_or_get_profile(
        session_id="session_existing",
        email="test@example.com"
    )
    
    # Assert
    assert result.id == "usr_test_123"
    mock_users_collection.create_user.assert_not_called()
    assert "session_existing" in profile_manager.sessions

@pytest.mark.asyncio
async def test_create_or_get_profile_existing_session(profile_manager, mock_users_collection, sample_user):
    """Test getting profile with existing session."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_existing"] = SessionData(
        session_id="session_existing",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.create_or_get_profile(
        session_id="session_existing",
        email="test@example.com"
    )
    
    # Assert
    assert result.id == "usr_test_123"
    mock_users_collection.get_user.assert_called_once_with("usr_test_123")

@pytest.mark.asyncio
async def test_get_profile_by_session(profile_manager, mock_users_collection, sample_user):
    """Test getting profile by session ID."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.get_profile_by_session("session_test")
    
    # Assert
    assert result.id == "usr_test_123"
    mock_users_collection.get_user.assert_called_once_with("usr_test_123")

@pytest.mark.asyncio
async def test_get_profile_by_session_not_found(profile_manager, mock_users_collection):
    """Test getting profile by non-existent session."""
    # Setup
    profile_manager.users = mock_users_collection
    
    # Execute
    result = await profile_manager.get_profile_by_session("nonexistent_session")
    
    # Assert
    assert result is None

@pytest.mark.asyncio
async def test_get_profile(profile_manager, mock_users_collection, sample_user):
    """Test getting profile by user ID."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.get_profile("usr_test_123")
    
    # Assert
    assert result.id == "usr_test_123"
    mock_users_collection.get_user.assert_called_once_with("usr_test_123")

# ============================================================================
# PREFERENCE MANAGEMENT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_update_preferences_success(profile_manager, mock_users_collection, sample_user):
    """Test successful preference update."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.update_preferences.return_value = True
    
    preferences = {"language": "nl", "city": "Rotterdam"}
    
    # Execute
    result = await profile_manager.update_preferences("session_test", preferences)
    
    # Assert
    assert result is True
    mock_users_collection.update_preferences.assert_called_once_with("usr_test_123", preferences)

@pytest.mark.asyncio
async def test_update_preferences_no_user(profile_manager, mock_users_collection):
    """Test preference update with no user."""
    # Setup
    profile_manager.users = mock_users_collection
    
    # Execute
    result = await profile_manager.update_preferences("nonexistent_session", {"language": "nl"})
    
    # Assert
    assert result is False

# ============================================================================
# INTERACTION TRACKING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_track_interaction_search(profile_manager, mock_users_collection, sample_user):
    """Test tracking search interaction."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.add_search_history.return_value = True
    
    # Execute
    result = await profile_manager.track_interaction(
        session_id="session_test",
        interaction_type="search",
        data={"query": "jazz concerts"}
    )
    
    # Assert
    assert result is True
    mock_users_collection.add_search_history.assert_called_once_with("usr_test_123", "jazz concerts")

@pytest.mark.asyncio
async def test_track_interaction_event_click(profile_manager, mock_users_collection, sample_user):
    """Test tracking event click interaction."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.add_favorite_event.return_value = True
    
    # Execute
    result = await profile_manager.track_interaction(
        session_id="session_test",
        interaction_type="event_click",
        data={"event_id": "evt_123"}
    )
    
    # Assert
    assert result is True
    mock_users_collection.add_favorite_event.assert_called_once_with("usr_test_123", "evt_123")

@pytest.mark.asyncio
async def test_track_interaction_venue_interest(profile_manager, mock_users_collection, sample_user):
    """Test tracking venue interest interaction."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.add_favorite_venue.return_value = True
    
    # Execute
    result = await profile_manager.track_interaction(
        session_id="session_test",
        interaction_type="venue_interest",
        data={"venue_name": "Concertgebouw"}
    )
    
    # Assert
    assert result is True
    mock_users_collection.add_favorite_venue.assert_called_once_with("usr_test_123", "Concertgebouw")

# ============================================================================
# PERSONALIZATION CONTEXT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_get_personalization_context_authenticated(profile_manager, mock_users_collection, sample_user):
    """Test getting personalization context for authenticated user."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.get_personalization_context("session_test")
    
    # Assert
    assert result["is_anonymous"] is False
    assert result["user_id"] == "usr_test_123"
    assert result["language"] == "en"
    assert result["location"] == "Amsterdam"
    assert "music" in result["preferences"]["categories"]

@pytest.mark.asyncio
async def test_get_personalization_context_anonymous(profile_manager, mock_users_collection):
    """Test getting personalization context for anonymous user."""
    # Setup
    profile_manager.users = mock_users_collection
    
    # Execute
    result = await profile_manager.get_personalization_context("nonexistent_session")
    
    # Assert
    assert result["is_anonymous"] is True

# ============================================================================
# DATA EXPORT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_export_user_data_success(profile_manager, mock_users_collection, sample_user):
    """Test successful user data export."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user.return_value = sample_user
    
    # Execute
    result = await profile_manager.export_user_data("usr_test_123")
    
    # Assert
    assert result is not None
    assert result["profile"]["id"] == "usr_test_123"
    assert "export_timestamp" in result
    assert result["data_version"] == "1.0"

@pytest.mark.asyncio
async def test_export_user_data_not_found(profile_manager, mock_users_collection):
    """Test user data export for non-existent user."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user.return_value = None
    
    # Execute
    result = await profile_manager.export_user_data("nonexistent_user")
    
    # Assert
    assert result is None

# ============================================================================
# PROFILE DELETION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_delete_profile_hard(profile_manager, mock_users_collection):
    """Test hard profile deletion."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.delete_user.return_value = True
    
    # Execute
    result = await profile_manager.delete_profile("usr_test_123", hard_delete=True)
    
    # Assert
    assert result is True
    mock_users_collection.delete_user.assert_called_once_with("usr_test_123")
    assert "session_test" not in profile_manager.sessions

@pytest.mark.asyncio
async def test_delete_profile_soft(profile_manager, mock_users_collection, sample_user):
    """Test soft profile deletion."""
    # Setup
    profile_manager.users = mock_users_collection
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.update_user.return_value = True
    
    # Execute
    result = await profile_manager.delete_profile("usr_test_123", hard_delete=False)
    
    # Assert
    assert result is True
    mock_users_collection.update_user.assert_called_once()
    # Check that user was marked as deleted
    updated_user = mock_users_collection.update_user.call_args[0][0]
    assert updated_user.display_name == "[DELETED]"
    assert updated_user.email is None

# ============================================================================
# SESSION MANAGEMENT TESTS
# ============================================================================

def test_create_session(profile_manager):
    """Test session creation."""
    # Execute
    session_id = profile_manager.create_session(
        user_email="test@example.com",
        ip_address="127.0.0.1",
        user_agent="TestAgent/1.0"
    )
    
    # Assert
    assert session_id.startswith("session_")
    assert session_id in profile_manager.sessions
    session = profile_manager.sessions[session_id]
    assert session.data["user_email"] == "test@example.com"
    assert session.ip_address == "127.0.0.1"

def test_get_session(profile_manager):
    """Test session retrieval."""
    # Setup
    session_id = profile_manager.create_session(user_email="test@example.com")
    
    # Execute
    session = profile_manager.get_session(session_id)
    
    # Assert
    assert session is not None
    assert session.session_id == session_id

def test_get_session_not_found(profile_manager):
    """Test getting non-existent session."""
    # Execute
    session = profile_manager.get_session("nonexistent_session")
    
    # Assert
    assert session is None

def test_get_active_sessions(profile_manager):
    """Test getting active sessions."""
    # Setup
    session_id1 = profile_manager.create_session(user_email="test1@example.com")
    session_id2 = profile_manager.create_session(user_email="test2@example.com")
    
    # Execute
    active_sessions = profile_manager.get_active_sessions()
    
    # Assert
    assert len(active_sessions) == 2
    session_ids = [s.session_id for s in active_sessions]
    assert session_id1 in session_ids
    assert session_id2 in session_ids

def test_clear_session(profile_manager):
    """Test clearing specific session."""
    # Setup
    session_id = profile_manager.create_session(user_email="test@example.com")
    
    # Execute
    result = profile_manager.clear_session(session_id)
    
    # Assert
    assert result is True
    assert session_id not in profile_manager.sessions

def test_clear_session_not_found(profile_manager):
    """Test clearing non-existent session."""
    # Execute
    result = profile_manager.clear_session("nonexistent_session")
    
    # Assert
    assert result is False

# ============================================================================
# USER CONTEXT TESTS
# ============================================================================

def test_get_user_context_authenticated(profile_manager, sample_user):
    """Test getting user context for authenticated user."""
    # Setup
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    
    # Execute
    context = profile_manager.get_user_context("session_test")
    
    # Assert
    assert context.session_id == "session_test"
    assert context.user_id == "usr_test_123"
    assert context.is_anonymous is False

def test_get_user_context_anonymous(profile_manager):
    """Test getting user context for anonymous user."""
    # Execute
    context = profile_manager.get_user_context("nonexistent_session")
    
    # Assert
    assert context.session_id == "nonexistent_session"
    assert context.user_id is None
    assert context.is_anonymous is True

# ============================================================================
# EDGE CASES AND ERROR HANDLING
# ============================================================================

@pytest.mark.asyncio
async def test_initialize_multiple_calls(profile_manager, mock_users_collection):
    """Test that multiple initialize calls don't cause issues."""
    # Setup
    profile_manager.users = mock_users_collection
    
    # Execute
    await profile_manager.initialize()
    await profile_manager.initialize()  # Second call
    
    # Assert - should only initialize once
    assert profile_manager.initialized is True
    mock_users_collection.initialize.assert_called_once()

@pytest.mark.asyncio
async def test_track_interaction_implicit_preferences(profile_manager, mock_users_collection, sample_user):
    """Test tracking implicit preference interaction."""
    # Setup
    profile_manager.users = mock_users_collection
    profile_manager.sessions["session_test"] = SessionData(
        session_id="session_test",
        user_id="usr_test_123"
    )
    mock_users_collection.get_user.return_value = sample_user
    mock_users_collection.update_preferences.return_value = True
    
    # Execute
    result = await profile_manager.track_interaction(
        session_id="session_test",
        interaction_type="preference_implicit",
        data={"location": "Rotterdam", "category": "music", "price": 25}
    )
    
    # Assert
    assert result is True
    mock_users_collection.update_preferences.assert_called_once()

def test_session_cleanup_expired(profile_manager):
    """Test that expired sessions are cleaned up."""
    # Setup - create old session
    old_session = SessionData(
        session_id="old_session",
        created_at=datetime.now() - timedelta(days=2),
        last_activity=datetime.now() - timedelta(days=2)
    )
    profile_manager.sessions["old_session"] = old_session
    
    # Create recent session
    recent_id = profile_manager.create_session()
    
    # Execute - get active sessions (triggers cleanup)
    active_sessions = profile_manager.get_active_sessions()
    
    # Assert - old session should be cleaned up
    assert len(active_sessions) == 1
    assert active_sessions[0].session_id == recent_id
    assert "old_session" not in profile_manager.sessions
