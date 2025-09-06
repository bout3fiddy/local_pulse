"""
Test Users Collection - Comprehensive User Management Tests

Purpose:
    Validate UsersCollection CRUD operations, preference management,
    and history tracking functionality.

Test Coverage:
    - User CRUD operations (create, read, update, delete)
    - Preference management and validation
    - Search history tracking
    - Favorite events and venues
    - Edge cases and error handling

Navigation Guide:
    1. Setup and fixtures (lines 30-80)
    2. User CRUD tests (lines 81-200)
    3. Preference management tests (lines 201-300)
    4. History tracking tests (lines 301-400)
    5. Edge cases and validation (lines 401-500)

Design Decisions:
    - Mock ChromaDB for isolated testing
    - Privacy-focused test data
    - Comprehensive validation coverage
    - Performance boundary testing

Dependencies:
    - Used by: CI/CD pipeline, development testing
    - Depends on: pytest, mock, datetime
    - External: None (fully mocked)
"""

import pytest
from unittest.mock import Mock, AsyncMock
from datetime import datetime, timedelta

from de_onderbuik_v4.core.collections.users_collection import UsersCollection
from de_onderbuik_v4.core.models.user_model import UserModel, UserPreferences
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def mock_db_manager():
    """Create mock database manager."""
    manager = Mock(spec=ChromaDBManager)
    manager.get_collection = AsyncMock()
    return manager

@pytest.fixture
def mock_collection():
    """Create mock ChromaDB collection."""
    collection = AsyncMock()
    collection.add = AsyncMock()
    collection.get = AsyncMock()
    collection.update = AsyncMock()
    collection.delete = AsyncMock()
    collection.count = AsyncMock(return_value=0)
    return collection

@pytest.fixture
async def users_collection(mock_db_manager, mock_collection):
    """Create users collection with mocked dependencies."""
    mock_db_manager.get_collection.return_value = mock_collection
    
    collection = UsersCollection(mock_db_manager)
    await collection.initialize()
    
    return collection

@pytest.fixture
def sample_user():
    """Create sample user for testing."""
    return UserModel(
        email="test@example.com",
        display_name="Test User",
        preferences=UserPreferences(
            language="nl",
            city="Amsterdam",
            categories=["music", "arts"],
            price_range_max=50.0
        )
    )

@pytest.fixture
def sample_preferences():
    """Create sample preferences for testing."""
    return {
        "language": "en",
        "city": "Utrecht",
        "max_distance_km": 15,
        "categories": ["theater", "music"],
        "price_range_min": 10.0,
        "price_range_max": 75.0,
        "notification_enabled": True
    }

# ============================================================================
# USER CRUD OPERATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_create_user_with_email(users_collection, mock_collection):
    """Test user creation with email."""
    # Act
    user = await users_collection.create_user(
        email="newuser@example.com",
        preferences={"language": "nl", "city": "Amsterdam"}
    )
    
    # Assert
    assert user.email == "newuser@example.com"
    assert user.preferences.language == "nl"
    assert user.preferences.city == "Amsterdam"
    assert user.id.startswith("usr_")
    
    mock_collection.add.assert_called_once()

@pytest.mark.asyncio
async def test_create_user_without_email(users_collection, mock_collection):
    """Test user creation without email (anonymous user)."""
    # Act
    user = await users_collection.create_user()
    
    # Assert
    assert user.email is None
    assert user.id.startswith("usr_")
    assert user.preferences.language == "en"  # Default
    
    mock_collection.add.assert_called_once()

@pytest.mark.asyncio
async def test_create_user_with_preferences(users_collection, sample_preferences, mock_collection):
    """Test user creation with custom preferences."""
    # Act
    user = await users_collection.create_user(
        email="prefs@example.com",
        preferences=sample_preferences
    )
    
    # Assert
    assert user.preferences.language == "en"
    assert user.preferences.city == "Utrecht"
    assert user.preferences.max_distance_km == 15
    assert "theater" in user.preferences.categories
    assert user.preferences.notification_enabled is True

@pytest.mark.asyncio
async def test_get_user_success(users_collection, sample_user, mock_collection):
    """Test successful user retrieval."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    # Act
    retrieved_user = await users_collection.get_user(sample_user.id)
    
    # Assert
    assert retrieved_user is not None
    assert retrieved_user.id == sample_user.id
    assert retrieved_user.email == sample_user.email
    assert retrieved_user.display_name == sample_user.display_name

@pytest.mark.asyncio
async def test_get_user_not_found(users_collection, mock_collection):
    """Test user retrieval when user doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    retrieved_user = await users_collection.get_user("nonexistent_id")
    
    # Assert
    assert retrieved_user is None

@pytest.mark.asyncio
async def test_get_user_by_email_success(users_collection, sample_user, mock_collection):
    """Test user retrieval by email."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    # Act
    retrieved_user = await users_collection.get_user_by_email("test@example.com")
    
    # Assert
    assert retrieved_user is not None
    mock_collection.get.assert_called_with(
        where={"email": {"$eq": "test@example.com"}},
        include=["metadatas"]
    )

@pytest.mark.asyncio
async def test_get_user_by_email_not_found(users_collection, mock_collection):
    """Test user retrieval by email when not found."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    retrieved_user = await users_collection.get_user_by_email("notfound@example.com")
    
    # Assert
    assert retrieved_user is None

@pytest.mark.asyncio
async def test_update_user_success(users_collection, sample_user, mock_collection):
    """Test successful user update."""
    # Arrange
    sample_user.display_name = "Updated Name"
    sample_user.total_searches = 10
    
    # Act
    success = await users_collection.update_user(sample_user)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_delete_user_success(users_collection, mock_collection):
    """Test user deletion (hard delete for privacy)."""
    # Act
    success = await users_collection.delete_user("user_123")
    
    # Assert
    assert success is True
    mock_collection.delete.assert_called_once_with(ids=["user_123"])

# ============================================================================
# PREFERENCE MANAGEMENT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_update_preferences_success(users_collection, sample_user, mock_collection):
    """Test successful preference update."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    new_preferences = {
        "language": "de",
        "city": "Berlin",
        "max_distance_km": 20
    }
    
    # Act
    success = await users_collection.update_preferences(sample_user.id, new_preferences)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_update_preferences_user_not_found(users_collection, mock_collection):
    """Test preference update when user doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    success = await users_collection.update_preferences("nonexistent", {})
    
    # Assert
    assert success is False

@pytest.mark.asyncio
async def test_user_preferences_validation():
    """Test UserPreferences validation."""
    # Test valid preferences
    valid_prefs = UserPreferences(
        language="nl",
        categories=["music", "arts"],
        price_range_min=0,
        price_range_max=100
    )
    assert valid_prefs.language == "nl"
    
    # Test invalid language
    with pytest.raises(ValueError, match="Language must be one of"):
        UserPreferences(language="invalid")
    
    # Test invalid category
    with pytest.raises(ValueError, match="Invalid category"):
        UserPreferences(categories=["invalid_category"])

# ============================================================================
# HISTORY TRACKING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_add_search_history_success(users_collection, sample_user, mock_collection):
    """Test adding search query to history."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    # Act
    success = await users_collection.add_search_history(sample_user.id, "jazz concerts")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_add_search_history_user_not_found(users_collection, mock_collection):
    """Test adding search history when user doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    success = await users_collection.add_search_history("nonexistent", "query")
    
    # Assert
    assert success is False

@pytest.mark.asyncio
async def test_add_favorite_event_success(users_collection, sample_user, mock_collection):
    """Test adding favorite event."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    # Act
    success = await users_collection.add_favorite_event(sample_user.id, "evt_123")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_add_favorite_venue_success(users_collection, sample_user, mock_collection):
    """Test adding favorite venue."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_user.id],
        metadatas=[sample_user.to_metadata()]
    )
    
    # Act
    success = await users_collection.add_favorite_venue(sample_user.id, "Paradiso")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

# ============================================================================
# QUERY AND ANALYTICS TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_find_users_by_city(users_collection, mock_collection):
    """Test finding users by city."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    users = await users_collection.find_users_by_city("Amsterdam", limit=25)
    
    # Assert
    assert len(users) == 0
    mock_collection.get.assert_called_with(
        where={"city": {"$eq": "Amsterdam"}},
        limit=25,
        include=["metadatas"]
    )

@pytest.mark.asyncio
async def test_get_active_users(users_collection, mock_collection):
    """Test getting active users."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    users = await users_collection.get_active_users(days=7)
    
    # Assert
    assert len(users) == 0
    
    # Verify date filter
    call_args = mock_collection.get.call_args
    where_clause = call_args.kwargs["where"]
    assert "$gte" in where_clause["last_active"]

@pytest.mark.asyncio
async def test_get_stats(users_collection, mock_collection):
    """Test collection statistics."""
    # Arrange
    mock_collection.count.return_value = 150
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    stats = await users_collection.get_stats()
    
    # Assert
    assert stats["total_users"] == 150
    assert "active_last_30_days" in stats
    assert "languages" in stats
    assert "cities" in stats

# ============================================================================
# USER MODEL VALIDATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_user_model_id_generation():
    """Test automatic ID generation for users."""
    user = UserModel(email="test@example.com")
    
    assert user.id.startswith("usr_")
    assert len(user.id.split("_")) == 3  # usr_timestamp_hash

@pytest.mark.asyncio
async def test_user_model_search_history_limit():
    """Test search history limit enforcement."""
    user = UserModel()
    
    # Add more than 100 queries
    for i in range(120):
        user.add_search_query(f"query {i}")
    
    # Should keep only last 100
    assert len(user.search_history) == 100
    assert user.search_history[0] == "query 20"  # First 20 should be removed
    assert user.search_history[-1] == "query 119"

@pytest.mark.asyncio
async def test_user_model_favorites_limit():
    """Test favorites limit enforcement."""
    user = UserModel()
    
    # Add more than 50 events
    for i in range(60):
        user.add_favorite_event(f"evt_{i}")
    
    # Should keep only last 50
    assert len(user.favorite_events) == 50
    assert user.favorite_events[0] == "evt_10"
    
    # Add more than 20 venues
    for i in range(30):
        user.add_favorite_venue(f"venue_{i}")
    
    # Should keep only last 20
    assert len(user.favorite_venues) == 20
    assert user.favorite_venues[0] == "venue_10"

@pytest.mark.asyncio
async def test_user_model_metadata_serialization(sample_user):
    """Test user metadata serialization."""
    metadata = sample_user.to_metadata()
    
    # Verify required fields
    assert metadata["id"] == sample_user.id
    assert metadata["email"] == sample_user.email
    assert metadata["language"] == "nl"
    assert metadata["city"] == "Amsterdam"
    
    # Verify flattened categories
    assert metadata["categories"] == "music,arts"

@pytest.mark.asyncio
async def test_user_model_document_generation(sample_user):
    """Test searchable document generation."""
    document = sample_user.to_document()
    
    # Verify document contains searchable content
    assert "Test User" in document
    assert "Amsterdam" in document
    assert "music arts" in document
    assert "speaks nl" in document
