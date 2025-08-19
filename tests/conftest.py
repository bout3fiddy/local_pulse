"""
Global test configuration and fixtures for Local Pulse tests.

@author: Local Pulse Team
@version: 3.0.0
"""

import pytest
from unittest.mock import MagicMock
from typing import Dict, Any


@pytest.fixture
def sample_event_data():
    """Sample event data for testing."""
    return {
        "eventName": "Test Electronic Music Festival",
        "artists": ["DJ Test", "Producer Example"],
        "venue": {
            "name": "Test Venue Amsterdam",
            "address": "Amsterdam, Netherlands"
        },
        "date": {
            "rawText": "31 December 2025",
            "startDate_iso_8601": "2025-12-31",
            "endDate_iso_8601": "2025-12-31"
        },
        "time": {
            "rawText": "22:00 - 04:00",
            "startTime_24h": "22:00",
            "endTime_24h": "04:00"
        },
        "price": {
            "rawText": "Early Bird - €25",
            "priceRange": [25.0, 25.0],
            "currency": "EUR",
            "isFree": False
        },
        "fullExtractedText": "Test Electronic Music Festival",
        "extractionConfidence": 0.92
    }


@pytest.fixture
def mock_firestore_client():
    """Mock Firestore client for testing."""
    mock_client = MagicMock()
    mock_collection = MagicMock()
    mock_query = MagicMock()
    
    mock_client.collection.return_value = mock_collection
    mock_collection.where.return_value = mock_query
    mock_query.where.return_value = mock_query
    mock_query.limit.return_value = mock_query
    mock_query.stream.return_value = []
    
    return mock_client


@pytest.fixture
def mock_twilio_client():
    """Mock Twilio client for testing."""
    mock_client = MagicMock()
    mock_messages = MagicMock()
    mock_client.messages = mock_messages
    mock_messages.create.return_value = MagicMock(sid="test_message_sid")
    return mock_client


# Pytest configuration
def pytest_configure(config):
    """Configure pytest markers."""
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "requires_api: Tests that require API access")
    config.addinivalue_line("markers", "requires_db: Tests that require database access")
    config.addinivalue_line("markers", "conversational: Conversational feature tests")
    config.addinivalue_line("markers", "whatsapp: WhatsApp integration tests")
    config.addinivalue_line("markers", "pipeline: Pipeline processing tests")