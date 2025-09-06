"""
Test Organizers Collection - Comprehensive Organizer Management Tests

Purpose:
    Validate OrganizersCollection CRUD operations, budget tracking,
    and event management functionality.

Test Coverage:
    - Organizer CRUD operations (create, read, update, delete)
    - Budget tracking and enforcement
    - Event linking and management
    - Monthly budget reset logic
    - Edge cases and error handling

Navigation Guide:
    1. Setup and fixtures (lines 30-80)
    2. Organizer CRUD tests (lines 81-200)
    3. Budget management tests (lines 201-350)
    4. Event tracking tests (lines 351-450)
    5. Analytics and reporting (lines 451-500)

Design Decisions:
    - Mock ChromaDB for isolated testing
    - Decimal precision for budget calculations
    - Comprehensive budget validation
    - Monthly reset logic testing

Dependencies:
    - Used by: CI/CD pipeline, development testing
    - Depends on: pytest, mock, datetime, decimal
    - External: None (fully mocked)
"""

import pytest
from unittest.mock import Mock, AsyncMock
from datetime import datetime, date, timedelta
from decimal import Decimal

from de_onderbuik_v4.core.collections.organizers_collection import OrganizersCollection
from de_onderbuik_v4.core.models.organizer_model import OrganizerModel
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
async def organizers_collection(mock_db_manager, mock_collection):
    """Create organizers collection with mocked dependencies."""
    mock_db_manager.get_collection.return_value = mock_collection
    
    collection = OrganizersCollection(mock_db_manager)
    await collection.initialize()
    
    return collection

@pytest.fixture
def sample_organizer():
    """Create sample organizer for testing."""
    return OrganizerModel(
        name="Jazz Club Amsterdam",
        email="info@jazzclub.nl",
        organization="Amsterdam Jazz Foundation",
        monthly_budget=Decimal("25.00"),
        spent_this_month=Decimal("5.00")
    )

@pytest.fixture
def budget_test_organizer():
    """Create organizer for budget testing."""
    return OrganizerModel(
        name="Budget Test Organizer",
        email="budget@test.com",
        monthly_budget=Decimal("10.00"),
        spent_this_month=Decimal("8.50")
    )

# ============================================================================
# ORGANIZER CRUD OPERATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_create_organizer_basic(organizers_collection, mock_collection):
    """Test basic organizer creation."""
    # Act
    organizer = await organizers_collection.create_organizer(
        name="Test Organizer",
        email="test@organizer.com"
    )
    
    # Assert
    assert organizer.name == "Test Organizer"
    assert organizer.email == "test@organizer.com"
    assert organizer.id.startswith("org_")
    assert organizer.monthly_budget == Decimal("10.00")  # Default
    assert organizer.spent_this_month == Decimal("0.00")
    
    mock_collection.add.assert_called_once()

@pytest.mark.asyncio
async def test_create_organizer_with_organization(organizers_collection, mock_collection):
    """Test organizer creation with organization."""
    # Act
    organizer = await organizers_collection.create_organizer(
        name="Event Manager",
        email="manager@events.com",
        organization="Events Inc."
    )
    
    # Assert
    assert organizer.organization == "Events Inc."

@pytest.mark.asyncio
async def test_create_organizer_with_custom_budget(organizers_collection, mock_collection):
    """Test organizer creation with custom budget."""
    # Act
    organizer = await organizers_collection.create_organizer(
        name="Premium Organizer",
        email="premium@events.com",
        monthly_budget=Decimal("50.00")
    )
    
    # Assert
    assert organizer.monthly_budget == Decimal("50.00")

@pytest.mark.asyncio
async def test_get_organizer_success(organizers_collection, sample_organizer, mock_collection):
    """Test successful organizer retrieval."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_organizer.id],
        metadatas=[sample_organizer.to_metadata()]
    )
    
    # Act
    retrieved_organizer = await organizers_collection.get_organizer(sample_organizer.id)
    
    # Assert
    assert retrieved_organizer is not None
    assert retrieved_organizer.id == sample_organizer.id
    assert retrieved_organizer.name == sample_organizer.name
    assert retrieved_organizer.email == sample_organizer.email
    assert retrieved_organizer.monthly_budget == Decimal("25.00")

@pytest.mark.asyncio
async def test_get_organizer_not_found(organizers_collection, mock_collection):
    """Test organizer retrieval when not found."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    retrieved_organizer = await organizers_collection.get_organizer("nonexistent_id")
    
    # Assert
    assert retrieved_organizer is None

@pytest.mark.asyncio
async def test_get_organizer_by_email_success(organizers_collection, sample_organizer, mock_collection):
    """Test organizer retrieval by email."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_organizer.id],
        metadatas=[sample_organizer.to_metadata()]
    )
    
    # Act
    retrieved_organizer = await organizers_collection.get_organizer_by_email("info@jazzclub.nl")
    
    # Assert
    assert retrieved_organizer is not None
    mock_collection.get.assert_called_with(
        where={"email": {"$eq": "info@jazzclub.nl"}},
        include=["metadatas"]
    )

@pytest.mark.asyncio
async def test_update_organizer_success(organizers_collection, sample_organizer, mock_collection):
    """Test successful organizer update."""
    # Arrange
    sample_organizer.name = "Updated Jazz Club"
    sample_organizer.verified = True
    
    # Act
    success = await organizers_collection.update_organizer(sample_organizer)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

# ============================================================================
# BUDGET MANAGEMENT TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_check_and_use_budget_success(organizers_collection, sample_organizer, mock_collection):
    """Test successful budget usage."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_organizer.id],
        metadatas=[sample_organizer.to_metadata()]
    )
    
    # Act
    success = await organizers_collection.check_and_use_budget(sample_organizer.id, 2.50)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_check_and_use_budget_insufficient(organizers_collection, budget_test_organizer, mock_collection):
    """Test budget usage when insufficient funds."""
    # Arrange - organizer has spent 8.50 of 10.00 budget
    mock_collection.get.return_value = Mock(
        ids=[budget_test_organizer.id],
        metadatas=[budget_test_organizer.to_metadata()]
    )
    
    # Act - try to spend 2.00 (would exceed budget)
    success = await organizers_collection.check_and_use_budget(budget_test_organizer.id, 2.00)
    
    # Assert
    assert success is False
    # Should not call update since budget wasn't used
    mock_collection.update.assert_not_called()

@pytest.mark.asyncio
async def test_check_and_use_budget_exact_limit(organizers_collection, budget_test_organizer, mock_collection):
    """Test budget usage at exact limit."""
    # Arrange - organizer has spent 8.50 of 10.00 budget
    mock_collection.get.return_value = Mock(
        ids=[budget_test_organizer.id],
        metadatas=[budget_test_organizer.to_metadata()]
    )
    
    # Act - spend exactly remaining 1.50
    success = await organizers_collection.check_and_use_budget(budget_test_organizer.id, 1.50)
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_check_and_use_budget_organizer_not_found(organizers_collection, mock_collection):
    """Test budget usage when organizer doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    success = await organizers_collection.check_and_use_budget("nonexistent", 1.00)
    
    # Assert
    assert success is False

@pytest.mark.asyncio
async def test_get_remaining_budget(organizers_collection, sample_organizer, mock_collection):
    """Test getting remaining budget."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_organizer.id],
        metadatas=[sample_organizer.to_metadata()]
    )
    
    # Act
    remaining = await organizers_collection.get_remaining_budget(sample_organizer.id)
    
    # Assert
    assert remaining == Decimal("20.00")  # 25.00 - 5.00

@pytest.mark.asyncio
async def test_get_remaining_budget_not_found(organizers_collection, mock_collection):
    """Test getting remaining budget when organizer not found."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    remaining = await organizers_collection.get_remaining_budget("nonexistent")
    
    # Assert
    assert remaining is None

@pytest.mark.asyncio
async def test_budget_reset_logic():
    """Test monthly budget reset logic."""
    # Create organizer with last month's reset date
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com",
        monthly_budget=Decimal("10.00"),
        spent_this_month=Decimal("8.00"),
        budget_reset_date=date(2024, 12, 1)  # Previous month
    )
    
    # Check if reset is needed (should be True for new month)
    was_reset = organizer.check_budget_reset()
    
    # Assert
    assert was_reset is True
    assert organizer.spent_this_month == Decimal("0.00")
    assert organizer.budget_reset_date == date.today()

@pytest.mark.asyncio
async def test_budget_no_reset_same_month():
    """Test that budget doesn't reset in same month."""
    # Create organizer with current month's reset date
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com",
        spent_this_month=Decimal("5.00"),
        budget_reset_date=date.today()
    )
    
    # Check if reset is needed (should be False for same month)
    was_reset = organizer.check_budget_reset()
    
    # Assert
    assert was_reset is False
    assert organizer.spent_this_month == Decimal("5.00")  # Unchanged

# ============================================================================
# EVENT TRACKING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_add_event_success(organizers_collection, sample_organizer, mock_collection):
    """Test successful event addition."""
    # Arrange
    mock_collection.get.return_value = Mock(
        ids=[sample_organizer.id],
        metadatas=[sample_organizer.to_metadata()]
    )
    
    # Act
    success = await organizers_collection.add_event(sample_organizer.id, "evt_123")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_add_event_organizer_not_found(organizers_collection, mock_collection):
    """Test event addition when organizer doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    success = await organizers_collection.add_event("nonexistent", "evt_123")
    
    # Assert
    assert success is False

@pytest.mark.asyncio
async def test_remove_event_success(organizers_collection, mock_collection):
    """Test successful event removal."""
    # Arrange
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com",
        event_ids=["evt_123", "evt_456"],
        active_events=2
    )
    
    mock_collection.get.return_value = Mock(
        ids=[organizer.id],
        metadatas=[organizer.to_metadata()]
    )
    
    # Act
    success = await organizers_collection.remove_event(organizer.id, "evt_123")
    
    # Assert
    assert success is True
    mock_collection.update.assert_called_once()

@pytest.mark.asyncio
async def test_get_organizer_events(organizers_collection, mock_collection):
    """Test getting organizer's events."""
    # Arrange
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com",
        event_ids=["evt_123", "evt_456", "evt_789"]
    )
    
    mock_collection.get.return_value = Mock(
        ids=[organizer.id],
        metadatas=[organizer.to_metadata()]
    )
    
    # Act
    event_ids = await organizers_collection.get_organizer_events(organizer.id)
    
    # Assert
    assert len(event_ids) == 3
    assert "evt_123" in event_ids
    assert "evt_456" in event_ids
    assert "evt_789" in event_ids

@pytest.mark.asyncio
async def test_get_organizer_events_not_found(organizers_collection, mock_collection):
    """Test getting events when organizer doesn't exist."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    event_ids = await organizers_collection.get_organizer_events("nonexistent")
    
    # Assert
    assert event_ids == []

# ============================================================================
# ANALYTICS AND REPORTING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_get_active_organizers(organizers_collection, mock_collection):
    """Test getting active organizers."""
    # Arrange
    mock_collection.get.return_value = Mock(ids=[], metadatas=[])
    
    # Act
    organizers = await organizers_collection.get_active_organizers(days=7)
    
    # Assert
    assert len(organizers) == 0
    
    # Verify date filter
    call_args = mock_collection.get.call_args
    where_clause = call_args.kwargs["where"]
    assert "$gte" in where_clause["last_active"]

@pytest.mark.asyncio
async def test_get_budget_summary(organizers_collection, mock_collection):
    """Test budget summary calculation."""
    # Arrange
    mock_organizer_metadatas = [
        {
            "monthly_budget": "25.00",
            "spent_this_month": "10.00"
        },
        {
            "monthly_budget": "15.00", 
            "spent_this_month": "5.00"
        },
        {
            "monthly_budget": "30.00",
            "spent_this_month": "20.00"
        }
    ]
    
    mock_collection.get.return_value = Mock(
        ids=["org_1", "org_2", "org_3"],
        metadatas=mock_organizer_metadatas
    )
    
    # Act
    summary = await organizers_collection.get_budget_summary()
    
    # Assert
    assert summary["total_organizers"] == 3
    assert summary["total_monthly_budget"] == 70.0  # 25 + 15 + 30
    assert summary["total_spent_this_month"] == 35.0  # 10 + 5 + 20
    assert summary["remaining_budget"] == 35.0  # 70 - 35
    assert summary["budget_utilization_percentage"] == 50.0  # 35/70 * 100

@pytest.mark.asyncio
async def test_get_stats(organizers_collection, mock_collection):
    """Test collection statistics."""
    # Arrange
    mock_collection.count.return_value = 25
    mock_collection.get.side_effect = [
        # First call for get_budget_summary
        Mock(ids=["org_1"], metadatas=[{"monthly_budget": "10.00", "spent_this_month": "5.00"}]),
        # Second call for get_active_organizers
        Mock(ids=[], metadatas=[])
    ]
    
    # Act
    stats = await organizers_collection.get_stats()
    
    # Assert
    assert stats["total_organizers"] == 25
    assert "active_last_30_days" in stats
    assert "verified_organizers" in stats
    assert "total_monthly_budget" in stats
    assert "budget_utilization_percentage" in stats

# ============================================================================
# ORGANIZER MODEL VALIDATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_organizer_model_validation():
    """Test OrganizerModel validation rules."""
    # Test valid organizer
    valid_organizer = OrganizerModel(
        name="Valid Organizer",
        email="valid@example.com",
        monthly_budget=Decimal("20.00")
    )
    assert valid_organizer.id.startswith("org_")
    
    # Test validation errors
    with pytest.raises(ValueError, match="Budget amounts must be non-negative"):
        OrganizerModel(
            name="Test",
            email="test@example.com",
            monthly_budget=Decimal("-5.00")  # Negative budget should fail
        )

@pytest.mark.asyncio
async def test_organizer_model_budget_methods():
    """Test organizer budget management methods."""
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com",
        monthly_budget=Decimal("10.00"),
        spent_this_month=Decimal("3.00")
    )
    
    # Test has_budget
    assert organizer.has_budget(5.0) is True
    assert organizer.has_budget(8.0) is False
    
    # Test use_budget
    assert organizer.use_budget(2.0) is True
    assert organizer.spent_this_month == Decimal("5.00")
    assert organizer.use_budget(6.0) is False  # Would exceed budget
    
    # Test get_remaining_budget
    assert organizer.get_remaining_budget() == Decimal("5.00")
    
    # Test get_budget_percentage_used
    assert organizer.get_budget_percentage_used() == 50.0

@pytest.mark.asyncio
async def test_organizer_model_event_tracking():
    """Test organizer event tracking methods."""
    organizer = OrganizerModel(
        name="Test Organizer",
        email="test@example.com"
    )
    
    # Test add_event
    organizer.add_event("evt_123")
    assert "evt_123" in organizer.event_ids
    assert organizer.total_events == 1
    assert organizer.active_events == 1
    
    # Test add duplicate event (should not duplicate)
    organizer.add_event("evt_123")
    assert organizer.event_ids.count("evt_123") == 1
    
    # Test remove_event
    organizer.remove_event("evt_123")
    assert "evt_123" not in organizer.event_ids
    assert organizer.active_events == 0

@pytest.mark.asyncio
async def test_organizer_model_metadata_serialization(sample_organizer):
    """Test organizer metadata serialization."""
    metadata = sample_organizer.to_metadata()
    
    # Verify required fields
    assert metadata["id"] == sample_organizer.id
    assert metadata["name"] == sample_organizer.name
    assert metadata["email"] == sample_organizer.email
    assert metadata["monthly_budget"] == 25.0
    assert metadata["spent_this_month"] == 5.0

@pytest.mark.asyncio
async def test_organizer_model_document_generation(sample_organizer):
    """Test searchable document generation."""
    document = sample_organizer.to_document()
    
    # Verify document contains searchable content
    assert "Jazz Club Amsterdam" in document
    assert "Amsterdam Jazz Foundation" in document
    assert "info@jazzclub.nl" in document
    assert "budget €25.00" in document
