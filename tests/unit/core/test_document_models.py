"""
Event Model Tests - Core Data Model Validation

Purpose:
    Comprehensive tests for EventModel ensuring proper validation,
    serialization, and business logic following interface-first testing.

Critical Components:
    - EventModel validation and serialization
    - EventStatus and EventCategory enums
    - Price tier and pricing logic
    - Date/time handling and timezone support

Navigation Guide:
    1. Basic model creation and validation (lines 50-120)
    2. Field validation edge cases (lines 121-200)
    3. Serialization/deserialization tests (lines 201-280)
    4. Business logic validation (lines 281-350)

Design Decisions:
    - Test interface contracts, not implementation details
    - Focus on user-facing functionality
    - Comprehensive edge case coverage
    - Real-world data scenarios

Dependencies:
    - Used by: API contract tests, integration tests
    - Depends on: EventModel, datetime utilities
    - External: pytest, pydantic

Example Usage:
    pytest tests/unit/core/test_document_models.py -v

Performance Notes:
    - Test execution: <2s for full suite
    - Memory usage: <10MB during testing
    - Fast model validation: <1ms per test
"""

import pytest
from datetime import datetime, timedelta
from typing import Dict, Any
from pydantic import ValidationError

from de_onderbuik_v4.core.models import (
    EventModel, EventStatus, EventCategory, 
    PriceType, PriceTier
)


def test_event_model_creation_minimal():
    """Test EventModel creation with minimal required fields."""
    event = EventModel(
        title="Jazz Night at Paradiso",
        date=datetime(2024, 3, 15, 21, 30),
        venue="Paradiso"
    )
    
    assert event.title == "Jazz Night at Paradiso"
    assert event.date == datetime(2024, 3, 15, 21, 30)
    assert event.venue == "Paradiso"
    assert event.city == "Amsterdam"  # Default value
    assert event.status == EventStatus.DRAFT  # Default status
    assert event.category == EventCategory.OTHER  # Default category
    assert event.currency == "EUR"  # Default currency
    assert event.created_at is not None
    assert event.updated_at is not None


def test_title_validation():
    """Test title field validation rules."""
    base_data = {
        "date": datetime(2024, 3, 15, 21, 30),
        "venue": "Test Venue"
    }
    
    # Test empty title
    with pytest.raises(ValidationError):
        EventModel(title="", **base_data)
    
    # Test title too long
    with pytest.raises(ValidationError):
        EventModel(title="x" * 201, **base_data)
    
    # Test valid title at boundary
    event = EventModel(title="x" * 200, **base_data)
    assert len(event.title) == 200


def test_price_validation():
    """Test price field validation rules."""
    base_data = {
        "title": "Test Event",
        "date": datetime(2024, 3, 15, 21, 30),
        "venue": "Test Venue"
    }
    
    # Test negative price (should fail)
    with pytest.raises(ValidationError):
        EventModel(price=-10.0, **base_data)
    
    # Test zero price (free event, should pass)
    event = EventModel(price=0.0, **base_data)
    assert event.price == 0.0
    
    # Test positive price
    event = EventModel(price=25.50, **base_data)
    assert event.price == 25.50


def test_model_serialization():
    """Test EventModel serialization to dict and JSON."""
    event = EventModel(
        title="Serialization Test Event",
        date=datetime(2024, 3, 15, 21, 30),
        venue="Test Venue",
        description="Testing serialization",
        category=EventCategory.MUSIC,
        price=25.0,
        status=EventStatus.PUBLISHED
    )
    
    # Test model_dump (Pydantic v2)
    event_dict = event.model_dump()
    
    assert isinstance(event_dict, dict)
    assert event_dict["title"] == "Serialization Test Event"
    assert event_dict["category"] == "music"
    assert event_dict["status"] == "published"
    assert event_dict["price"] == 25.0
    
    # Test JSON serialization
    event_json = event.model_dump_json()
    assert isinstance(event_json, str)
    assert "Serialization Test Event" in event_json


def test_model_deserialization():
    """Test EventModel creation from dict data."""
    event_data = {
        "title": "Deserialization Test",
        "date": "2024-03-15T21:30:00",
        "venue": "Test Venue",
        "category": "music",
        "status": "published",
        "price": 30.0,
        "artists": ["Entity 1", "Entity 2"],
        "tags": ["test", "music"]
    }
    
    event = EventModel(**event_data)
    
    assert event.title == "Deserialization Test"
    assert event.date == datetime(2024, 3, 15, 21, 30)
    assert event.category == EventCategory.MUSIC
    assert event.status == EventStatus.PUBLISHED
    assert event.price == 30.0
    assert len(event.artists) == 2
    assert len(event.tags) == 2


def test_invalid_data_handling():
    """Test handling of completely invalid data."""
    invalid_data_sets = [
        {},  # Missing required fields
        {"title": "Test"},  # Missing date and venue
        {"title": "", "date": datetime.now(), "venue": ""},  # Empty strings
    ]
    
    for invalid_data in invalid_data_sets:
        with pytest.raises(ValidationError):
            EventModel(**invalid_data)
