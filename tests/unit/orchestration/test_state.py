"""
Tests for Orchestration State Management

Purpose:
    Test state definitions, creation, and extraction for LangGraph orchestration.
    Validates proper state handling and type safety.

Test Coverage:
    - State creation and validation
    - Input/output state extraction
    - Intent type handling
    - State reducer functionality
    - Edge cases and error conditions
"""

import pytest
from unittest.mock import Mock
from datetime import datetime

from de_onderbuik_v4.core.orchestration.state import (
    AppState, InputState, OutputState, IntentType, ChatState,
    create_initial_state, extract_output_state
)


def test_intent_type_enum():
    """Test IntentType enum values."""
    assert IntentType.DISCOVERY.value == "discovery"
    assert IntentType.ORGANIZER.value == "organizer"
    assert IntentType.ENTITY_INFO.value == "entity_info"
    assert IntentType.PROFILE_UPDATE.value == "profile_update"
    assert IntentType.GREETING.value == "greeting"
    assert IntentType.UNKNOWN.value == "unknown"


def test_create_initial_state():
    """Test initial state creation."""
    query = "Find jazz concerts tonight"
    user_id = "user123"
    session_id = "session456"
    organizer_id = "org789"
    
    state = create_initial_state(
        query=query,
        user_id=user_id,
        session_id=session_id,
        organizer_id=organizer_id
    )
    
    # Verify required fields
    assert state["query"] == query
    assert state["user_id"] == user_id
    assert state["session_id"] == session_id
    assert state["organizer_id"] == organizer_id
    assert state["user_language"] == "en"  # Default
    
    # Verify generated fields
    assert "correlation_id" in state
    assert state["correlation_id"] is not None
    
    # Verify list fields initialized
    assert state["messages"] == []
    assert state["tool_calls"] == []
    assert state["tool_results"] == []
    assert state["errors"] == []
    assert state["active_entities"] == []


def test_create_initial_state_minimal():
    """Test initial state creation with minimal parameters."""
    query = "Hello"
    
    state = create_initial_state(query=query)
    
    assert state["query"] == query
    assert state["user_id"] is None
    assert state["organizer_id"] is None
    assert "session_id" in state  # Generated
    assert "correlation_id" in state  # Generated


def test_extract_output_state():
    """Test output state extraction."""
    app_state = AppState(
        response="Here are some jazz concerts for you",
        response_metadata={"strategy": "template", "cost_usd": 0.0},
        session_id="session123",
        detected_intent=IntentType.DISCOVERY,
        confidence_score=0.85,
        user_language="en"
    )
    
    output = extract_output_state(app_state)
    
    assert output["response"] == "Here are some jazz concerts for you"
    assert output["response_metadata"] == {"strategy": "template", "cost_usd": 0.0}
    assert output["session_id"] == "session123"
    assert output["detected_intent"] == "discovery"
    assert output["confidence_score"] == 0.85
    assert output["language_used"] == "en"


def test_extract_output_state_with_none_intent():
    """Test output state extraction with None intent."""
    app_state = AppState(
        response="Hello",
        session_id="session123",
        detected_intent=None,
        confidence_score=0.0,
        user_language="en"
    )
    
    output = extract_output_state(app_state)
    
    assert output["detected_intent"] == "unknown"
    assert output["confidence_score"] == 0.0


def test_extract_output_state_defaults():
    """Test output state extraction with missing fields."""
    app_state = AppState()
    
    output = extract_output_state(app_state)
    
    assert output["response"] == ""
    assert output["response_metadata"] == {}
    assert output["session_id"] == ""
    assert output["detected_intent"] == "unknown"
    assert output["confidence_score"] == 0.0
    assert output["language_used"] == "en"


def test_app_state_list_field_types():
    """Test that list fields in AppState handle proper types."""
    state = AppState()
    
    # Test that we can add to list fields
    state["tool_calls"] = [{"tool": "test", "params": {}}]
    state["tool_results"] = [{"result": "success"}]
    state["errors"] = [{"type": "test_error", "message": "test"}]
    state["active_entities"] = ["entity1", "entity2"]
    
    assert len(state["tool_calls"]) == 1
    assert len(state["tool_results"]) == 1
    assert len(state["errors"]) == 1
    assert len(state["active_entities"]) == 2


def test_chat_state_minimal():
    """Test minimal ChatState functionality."""
    state = ChatState(
        user_id="user123",
        session_id="session456",
        user_language="nl",
        detected_intent=IntentType.GREETING
    )
    
    assert state["user_id"] == "user123"
    assert state["session_id"] == "session456"
    assert state["user_language"] == "nl"
    assert state["detected_intent"] == IntentType.GREETING


@pytest.mark.parametrize("intent,expected", [
    (IntentType.DISCOVERY, "discovery"),
    (IntentType.ORGANIZER, "organizer"),
    (IntentType.ENTITY_INFO, "entity_info"),
    (IntentType.PROFILE_UPDATE, "profile_update"),
    (IntentType.GREETING, "greeting"),
    (IntentType.UNKNOWN, "unknown"),
])
def test_intent_type_values(intent, expected):
    """Test all intent type values."""
    assert intent.value == expected


def test_state_type_annotations():
    """Test that state has proper type annotations."""
    # This test ensures our TypedDict definitions are valid
    state = AppState(
        query="test query",
        user_id="user123",
        detected_intent=IntentType.DISCOVERY,
        confidence_score=0.8,
        tool_calls=[],
        tool_results=[],
        errors=[],
        active_entities=[]
    )
    
    # Should not raise type errors
    assert isinstance(state["query"], str)
    assert isinstance(state["confidence_score"], float)
    assert isinstance(state["tool_calls"], list)


def test_input_state_validation():
    """Test InputState structure."""
    input_state = InputState(
        query="Find concerts",
        user_id="user123",
        session_id="session456",
        organizer_id="org789"
    )
    
    assert input_state["query"] == "Find concerts"
    assert input_state["user_id"] == "user123"
    assert input_state["session_id"] == "session456"
    assert input_state["organizer_id"] == "org789"


def test_output_state_validation():
    """Test OutputState structure."""
    output_state = OutputState(
        response="Here are your results",
        response_metadata={"cost": 0.001},
        session_id="session123",
        detected_intent="discovery",
        confidence_score=0.9,
        language_used="en"
    )
    
    assert output_state["response"] == "Here are your results"
    assert output_state["response_metadata"] == {"cost": 0.001}
    assert output_state["session_id"] == "session123"
    assert output_state["detected_intent"] == "discovery"
    assert output_state["confidence_score"] == 0.9
    assert output_state["language_used"] == "en"
