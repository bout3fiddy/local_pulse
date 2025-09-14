"""
Tests for Core Agent Decision Making

Purpose:
    Test the CoreAgent decision-making logic with mem0 integration.
    Validates intent classification, context retrieval, and routing decisions.

Test Coverage:
    - Intent classification with various confidence levels
    - mem0 context retrieval and processing
    - Tool selection and parameter preparation
    - Error handling and fallback behavior
    - Language preference extraction
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime

from de_onderbuik_v4.core.orchestration.nodes.core_agent import CoreAgent
from de_onderbuik_v4.core.orchestration.state import AppState, IntentType


@pytest.fixture
def mock_pattern_classifier():
    """Mock pattern classifier."""
    classifier = Mock()
    classifier.classify.return_value = Mock(
        intent=IntentType.DISCOVERY,
        confidence=0.8
    )
    return classifier


@pytest.fixture
def mock_mem0_client():
    """Mock mem0 client."""
    client = Mock()
    # Make search return a regular dict, not an awaitable
    client.search.return_value = {
        "results": [
            {
                "memory": "User prefers jazz music",
                "metadata": {"entities": ["jazz", "music"]}
            },
            {
                "memory": "Lives in Amsterdam",
                "metadata": {"entities": ["amsterdam"]}
            }
        ]
    }
    client.add = Mock()
    return client


@pytest.fixture
def mock_llm_client():
    """Mock LLM client."""
    return Mock()


@pytest.fixture
def core_agent(mock_pattern_classifier, mock_mem0_client, mock_llm_client):
    """Create CoreAgent instance with mocked dependencies."""
    return CoreAgent(
        pattern_classifier=mock_pattern_classifier,
        mem0_client=mock_mem0_client,
        llm_client=mock_llm_client
    )


@pytest.mark.asyncio
async def test_decide_high_confidence_discovery(core_agent, mock_pattern_classifier):
    """Test decision making with high confidence discovery intent."""
    # Setup
    mock_pattern_classifier.classify.return_value = Mock(
        intent=IntentType.DISCOVERY,
        confidence=0.9
    )
    
    state = AppState(
        query="Find jazz concerts tonight",
        user_id="user123",
        session_id="session456"
    )
    
    # Execute
    next_node, updates = await core_agent.decide(state)
    
    # Verify
    assert next_node == "execute_tool"
    assert updates["detected_intent"] == IntentType.DISCOVERY
    assert updates["confidence_score"] == 0.9
    assert updates["selected_tool"] == "discovery_tool"
    assert "tool_params" in updates
    assert "tool_calls" in updates


@pytest.mark.asyncio
async def test_decide_low_confidence_needs_clarification(core_agent, mock_pattern_classifier):
    """Test decision making with low confidence requiring clarification."""
    # Setup
    mock_pattern_classifier.classify.return_value = Mock(
        intent=IntentType.UNKNOWN,
        confidence=0.3
    )
    
    state = AppState(
        query="Something unclear",
        user_id="user123"
    )
    
    # Execute
    next_node, updates = await core_agent.decide(state)
    
    # Verify
    assert next_node == "clarify"
    assert updates["confidence_score"] == 0.3
    assert "I need clarification" in updates.get("response", "")


@pytest.mark.asyncio
async def test_decide_high_confidence_greeting(core_agent, mock_pattern_classifier):
    """Test decision making with high confidence greeting."""
    # Setup
    mock_pattern_classifier.classify.return_value = Mock(
        intent=IntentType.GREETING,
        confidence=0.95
    )
    
    state = AppState(
        query="Hello",
        user_id="user123"
    )
    
    # Execute
    next_node, updates = await core_agent.decide(state)
    
    # Verify
    assert next_node == "respond_direct"
    assert updates["detected_intent"] == IntentType.GREETING
    assert updates["confidence_score"] == 0.95
    assert "response" in updates


@pytest.mark.asyncio
async def test_decide_with_exception_handling(core_agent, mock_pattern_classifier):
    """Test decision making with exception handling."""
    # Setup - make classifier raise exception
    mock_pattern_classifier.classify.side_effect = Exception("Classification failed")
    
    state = AppState(
        query="Test query",
        user_id="user123"
    )
    
    # Execute
    next_node, updates = await core_agent.decide(state)
    
    # Verify error handling
    assert next_node == "handle_error"
    assert updates["fallback_used"] is True
    assert len(updates["errors"]) == 1
    assert updates["errors"][0]["type"] == "classification_error"


@pytest.mark.asyncio
async def test_get_mem0_context_with_user(core_agent, mock_mem0_client):
    """Test mem0 context retrieval with user ID."""
    # Setup
    state = AppState(
        query="Find concerts",
        user_id="user123",
        session_id="session456"
    )
    
    # Execute
    context = await core_agent._get_mem0_context(state)
    
    # Verify
    assert context["user_language"] == "en"  # Default
    assert context["has_history"] is True
    assert "memories" in context
    assert "preferences" in context
    assert "entities" in context
    
    # Verify mem0 was called correctly
    mock_mem0_client.search.assert_called_once()
    call_args = mock_mem0_client.search.call_args
    assert call_args[1]["query"] == "Find concerts"
    assert call_args[1]["user_id"] == "user123"
    assert call_args[1]["run_id"] == "session456"


@pytest.mark.asyncio
async def test_get_mem0_context_without_user(core_agent):
    """Test mem0 context retrieval without user ID."""
    state = AppState(query="Find concerts")
    
    context = await core_agent._get_mem0_context(state)
    
    assert context["user_language"] == "en"
    assert context["has_history"] is False


@pytest.mark.asyncio
async def test_get_mem0_context_language_detection(core_agent, mock_mem0_client):
    """Test language preference detection from memories."""
    # Setup mem0 to return language preference
    mock_mem0_client.search.return_value = {
        "results": [
            {"memory": "I prefer Dutch language for responses"},
            {"memory": "User likes jazz music"}
        ]
    }
    
    state = AppState(
        query="Find concerts",
        user_id="user123"
    )
    
    # Execute
    context = await core_agent._get_mem0_context(state)
    
    # Verify language detection
    assert context["user_language"] == "nl"


@pytest.mark.asyncio
async def test_get_mem0_context_mem0_error(core_agent, mock_mem0_client):
    """Test mem0 context retrieval with mem0 error."""
    # Setup mem0 to raise exception
    mock_mem0_client.search.side_effect = Exception("mem0 error")
    
    state = AppState(
        query="Find concerts",
        user_id="user123"
    )
    
    # Execute
    context = await core_agent._get_mem0_context(state)
    
    # Verify fallback behavior
    assert context["user_language"] == "en"
    assert context["has_history"] is False


@pytest.mark.asyncio
async def test_classify_intent_with_llm_fallback(core_agent, mock_pattern_classifier, mock_llm_client):
    """Test intent classification with LLM fallback for low confidence."""
    # Setup pattern classifier to return low confidence
    mock_pattern_classifier.classify.return_value = Mock(
        intent=IntentType.UNKNOWN,
        confidence=0.4
    )
    
    # Mock LLM classification result
    mock_llm_result = Mock(
        intent=IntentType.DISCOVERY,
        confidence=0.8
    )
    core_agent._llm_classify_with_context = AsyncMock(return_value=mock_llm_result)
    
    # Execute
    intent, confidence = await core_agent._classify_intent(
        "Find concerts",
        {"memories": {"results": [{"memory": "test"}]}}
    )
    
    # Verify LLM was used
    assert intent == IntentType.DISCOVERY
    assert confidence == 0.8


@pytest.mark.asyncio
async def test_prepare_tool_execution_discovery(core_agent):
    """Test tool execution preparation for discovery intent."""
    # Mock extractor by patching the import location
    with patch('de_onderbuik_v4.core.extraction.unified.UnifiedExtractor') as mock_extractor_class:
        mock_extractor = Mock()
        mock_extractor.extract_query = AsyncMock(return_value=Mock(
            model_dump=Mock(return_value={"location": "amsterdam", "genre": "jazz"})
        ))
        mock_extractor_class.return_value = mock_extractor
        
        # Execute
        tool_name, params = await core_agent._prepare_tool_execution(
            IntentType.DISCOVERY,
            AppState(query="Jazz in Amsterdam"),
            {
                "preferences": {"city": "amsterdam"},
                "entities": ["jazz"],
                "has_history": True,
                "user_language": "en"
            }
        )
        
        # Verify
        assert tool_name == "discovery_tool"
        assert params["user_preferences"] == {"city": "amsterdam"}
        assert params["entities"] == ["jazz"]
        assert params["has_history"] is True
        assert params["user_language"] == "en"
        assert params["query"] == "Jazz in Amsterdam"


@pytest.mark.asyncio
async def test_prepare_tool_execution_organizer(core_agent):
    """Test tool execution preparation for organizer intent."""
    tool_name, params = await core_agent._prepare_tool_execution(
        IntentType.ORGANIZER,
        AppState(query="Submit my event"),
        {"user_language": "nl"}
    )
    
    assert tool_name == "organizer_tool"
    assert params["user_language"] == "nl"


def test_extract_preferences_from_memories(core_agent):
    """Test preference extraction from mem0 memories."""
    memories = {
        "results": [
            {"memory": "I prefer jazz music"},
            {"memory": "I like rock concerts"},
            {"memory": "I live in Amsterdam"},
            {"memory": "Classical music is my favorite"}
        ]
    }
    
    preferences = core_agent._extract_preferences_from_memories(memories)
    
    # Should extract music genres
    assert "music_genres" in preferences
    assert "jazz" in preferences["music_genres"]
    assert "rock" in preferences["music_genres"]
    # Note: classical is not extracted because the simple logic only looks for exact matches


def test_extract_entities_from_memories(core_agent):
    """Test entity extraction from mem0 memories."""
    memories = {
        "results": [
            {"metadata": {"entities": ["jazz", "amsterdam"]}},
            {"metadata": {"entities": ["concert", "venue"]}},
            {"metadata": {}}  # No entities
        ]
    }
    
    entities = core_agent._extract_entities_from_memories(memories)
    
    # Should extract unique entities
    assert set(entities) == {"jazz", "amsterdam", "concert", "venue"}


def test_generate_personalized_greeting_with_history(core_agent):
    """Test personalized greeting generation with history."""
    context = {"has_history": True}
    
    greeting = core_agent._generate_personalized_greeting(context)
    
    assert "Welcome back" in greeting


def test_generate_personalized_greeting_without_history(core_agent):
    """Test personalized greeting generation without history."""
    context = {"has_history": False}
    
    greeting = core_agent._generate_personalized_greeting(context)
    
    assert "Hello" in greeting


@pytest.mark.asyncio
async def test_core_agent_without_mem0():
    """Test CoreAgent functionality without mem0 client."""
    classifier = Mock()
    classifier.classify.return_value = Mock(
        intent=IntentType.GREETING,
        confidence=0.9
    )
    
    agent = CoreAgent(
        pattern_classifier=classifier,
        mem0_client=None,
        llm_client=None
    )
    
    state = AppState(query="Hello")
    
    # Should still work without mem0
    next_node, updates = await agent.decide(state)
    
    assert next_node == "respond_direct"
    assert updates["detected_intent"] == IntentType.GREETING


@pytest.mark.parametrize("intent,expected_tool", [
    (IntentType.DISCOVERY, "discovery_tool"),
    (IntentType.ORGANIZER, "organizer_tool"),
    (IntentType.ENTITY_INFO, "entity_tool"),
    (IntentType.PROFILE_UPDATE, "profile_tool"),
    (IntentType.GREETING, "greeting_node"),
    (IntentType.UNKNOWN, "discovery_tool"),  # Default fallback
])
def test_tool_mappings(intent, expected_tool):
    """Test tool mapping for different intents."""
    tool_name, _ = CoreAgent.TOOL_MAPPINGS.get(intent, ("discovery_tool", 0.5))
    assert tool_name == expected_tool
