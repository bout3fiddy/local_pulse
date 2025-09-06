"""
Tests for FlowController - Natural Conversation Management

Purpose:
    Test suite for FlowController covering conversation flow patterns,
    topic tracking, clarification management, and transition handling.

Test Coverage:
    - Flow type determination
    - Topic tracking and transitions
    - Clarification detection and generation
    - Flow state management
    - Natural transition suggestions
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from de_onderbuik_v4.core.conversation.flow_controller import (
    FlowController,
    FlowType,
    FlowState,
    FlowDecision,
    TopicState,
    ClarificationContext,
    ClarificationManager,
    TopicTracker,
    TransitionHandler,
    FLOW_CONFIG
)

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def flow_controller():
    """FlowController instance."""
    return FlowController()

@pytest.fixture
def sample_topic_state():
    """Sample topic state."""
    return TopicState(
        current_topic="music",
        topic_confidence=0.8,
        topic_entities=["jazz", "concert", "amsterdam"],
        topic_start_turn=1,
        topic_duration_turns=3,
        previous_topics=["general"]
    )

@pytest.fixture
def sample_conversation_history():
    """Sample conversation history."""
    return [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi! How can I help?"},
        {"role": "user", "content": "Find jazz concerts"},
        {"role": "assistant", "content": "I can help with that. What city?"},
        {"role": "user", "content": "Amsterdam"}
    ]

@pytest.fixture
def sample_context():
    """Sample conversation context."""
    return {
        "user_preferences": {
            "language": "en",
            "city": "Amsterdam",
            "categories": ["music"]
        },
        "session_state": {
            "intent": "search_events"
        }
    }

# ============================================================================
# FLOW TYPE DETERMINATION TESTS
# ============================================================================

def test_determine_flow_type_linear(flow_controller):
    """Test linear flow type determination."""
    # Execute
    flow_type = flow_controller._determine_flow_type(
        user_message="Find jazz concerts",
        context={},
        topic_state=TopicState(),
        history=[]
    )
    
    # Assert
    assert flow_type == FlowType.LINEAR

def test_determine_flow_type_clarification(flow_controller):
    """Test clarification flow type determination."""
    # Execute
    flow_type = flow_controller._determine_flow_type(
        user_message="What do you mean by that?",
        context={},
        topic_state=TopicState(),
        history=[]
    )
    
    # Assert
    assert flow_type == FlowType.CLARIFICATION

def test_determine_flow_type_exploration(flow_controller):
    """Test exploration flow type determination."""
    # Execute
    flow_type = flow_controller._determine_flow_type(
        user_message="Tell me more about jazz events",
        context={},
        topic_state=TopicState(),
        history=[]
    )
    
    # Assert
    assert flow_type == FlowType.EXPLORATION

def test_determine_flow_type_multi_step(flow_controller):
    """Test multi-step flow type determination."""
    # Execute
    flow_type = flow_controller._determine_flow_type(
        user_message="First find concerts, then help me book tickets",
        context={},
        topic_state=TopicState(),
        history=[]
    )
    
    # Assert
    assert flow_type == FlowType.MULTI_STEP

def test_determine_flow_type_branch(flow_controller, sample_topic_state):
    """Test branch flow type determination."""
    # Setup topic state with previous topics
    sample_topic_state.current_topic = "arts"
    sample_topic_state.previous_topics = ["music", "theater"]
    
    # Execute
    flow_type = flow_controller._determine_flow_type(
        user_message="Let's go back to music events",
        context={},
        topic_state=sample_topic_state,
        history=[]
    )
    
    # Assert
    assert flow_type == FlowType.BRANCH

# ============================================================================
# FLOW STATE DETERMINATION TESTS
# ============================================================================

def test_determine_flow_state_starting(flow_controller):
    """Test starting flow state determination."""
    # Execute
    flow_state = flow_controller._determine_flow_state(
        flow_type=FlowType.LINEAR,
        topic_state=TopicState(),
        history=[]
    )
    
    # Assert
    assert flow_state == FlowState.STARTING

def test_determine_flow_state_clarifying(flow_controller):
    """Test clarifying flow state determination."""
    # Execute
    flow_state = flow_controller._determine_flow_state(
        flow_type=FlowType.CLARIFICATION,
        topic_state=TopicState(),
        history=[{"role": "user", "content": "test"}]
    )
    
    # Assert
    assert flow_state == FlowState.CLARIFYING

def test_determine_flow_state_completing(flow_controller):
    """Test completing flow state determination."""
    # Setup history with completion indicators
    history = [
        {"role": "user", "content": "Find events"},
        {"role": "assistant", "content": "Here are some events"},
        {"role": "user", "content": "Perfect, thank you!"}
    ]
    
    # Execute
    flow_state = flow_controller._determine_flow_state(
        flow_type=FlowType.LINEAR,
        topic_state=TopicState(),
        history=history
    )
    
    # Assert
    assert flow_state == FlowState.COMPLETING

def test_determine_flow_state_continuing(flow_controller):
    """Test continuing flow state determination."""
    # Setup normal conversation
    history = [
        {"role": "user", "content": "Find events"},
        {"role": "assistant", "content": "What type of events?"}
    ]
    
    # Execute
    flow_state = flow_controller._determine_flow_state(
        flow_type=FlowType.LINEAR,
        topic_state=TopicState(),
        history=history
    )
    
    # Assert
    assert flow_state == FlowState.CONTINUING

# ============================================================================
# CLARIFICATION MANAGER TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_assess_clarification_needs_ambiguous():
    """Test clarification needs assessment with ambiguous entities."""
    manager = ClarificationManager()
    
    # Execute
    context = await manager.assess_clarification_needs(
        user_message="I want to book that for tonight",
        context={},
        history=[]
    )
    
    # Assert
    assert len(context.ambiguous_entities) > 0
    assert "that" in context.ambiguous_entities

@pytest.mark.asyncio
async def test_assess_clarification_needs_missing_info():
    """Test clarification needs assessment with missing information."""
    manager = ClarificationManager()
    
    # Execute
    context = await manager.assess_clarification_needs(
        user_message="Find events",  # Missing location, time, category
        context={},
        history=[]
    )
    
    # Assert
    assert len(context.missing_information) > 0

@pytest.mark.asyncio
async def test_generate_clarifications_ambiguous():
    """Test clarification question generation for ambiguous entities."""
    manager = ClarificationManager()
    
    clarification_context = ClarificationContext(
        ambiguous_entities=["that", "it"],
        missing_information=[],
        unclear_intent=False
    )
    
    # Execute
    questions = await manager.generate_clarifications(clarification_context)
    
    # Assert
    assert len(questions) > 0
    assert any("more specific" in q for q in questions)

@pytest.mark.asyncio
async def test_generate_clarifications_missing_info():
    """Test clarification question generation for missing information."""
    manager = ClarificationManager()
    
    clarification_context = ClarificationContext(
        ambiguous_entities=[],
        missing_information=["location", "time"],
        unclear_intent=False
    )
    
    # Execute
    questions = await manager.generate_clarifications(clarification_context)
    
    # Assert
    assert len(questions) > 0
    assert any("city" in q.lower() for q in questions)
    assert any("when" in q.lower() for q in questions)

def test_detect_ambiguous_entities():
    """Test ambiguous entity detection."""
    manager = ClarificationManager()
    
    # Execute
    ambiguous = manager._detect_ambiguous_entities("I want to book that thing for tonight")
    
    # Assert
    assert "that" in ambiguous
    assert "thing" in ambiguous

def test_detect_missing_information():
    """Test missing information detection."""
    manager = ClarificationManager()
    
    # Execute
    missing = manager._detect_missing_information(
        message="Find events",
        context={}
    )
    
    # Assert
    assert "location" in missing or "category" in missing

# ============================================================================
# TOPIC TRACKER TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_track_topic_new_topic():
    """Test tracking new topic."""
    tracker = TopicTracker()
    
    # Execute
    topic_state = await tracker.track_topic(
        session_id="sess_test",
        user_message="Find jazz concerts",
        history=[]
    )
    
    # Assert
    assert topic_state.current_topic == "music"
    assert topic_state.topic_confidence > 0
    assert topic_state.topic_duration_turns == 1

@pytest.mark.asyncio
async def test_track_topic_continuation():
    """Test topic continuation tracking."""
    tracker = TopicTracker()
    
    # Setup existing topic state
    existing_state = TopicState(
        current_topic="music",
        topic_confidence=0.7,
        topic_duration_turns=2
    )
    tracker._topic_states = {"sess_test": existing_state}
    
    # Execute
    topic_state = await tracker.track_topic(
        session_id="sess_test",
        user_message="More jazz concerts please",
        history=[{"role": "user", "content": "prev"}]
    )
    
    # Assert
    assert topic_state.current_topic == "music"
    assert topic_state.topic_duration_turns == 3
    assert topic_state.topic_confidence >= 0.7  # Should boost or maintain

@pytest.mark.asyncio
async def test_track_topic_transition():
    """Test topic transition tracking."""
    tracker = TopicTracker()
    
    # Setup existing topic state
    existing_state = TopicState(
        current_topic="music",
        topic_confidence=0.8
    )
    tracker._topic_states = {"sess_test": existing_state}
    
    # Execute - transition to arts
    topic_state = await tracker.track_topic(
        session_id="sess_test",
        user_message="What about art exhibitions?",
        history=[{"role": "user", "content": "prev"}]
    )
    
    # Assert
    assert topic_state.current_topic == "arts"
    assert "music" in topic_state.previous_topics

def test_extract_topics():
    """Test topic extraction from messages."""
    tracker = TopicTracker()
    
    # Test music topic
    topics = tracker._extract_topics("Find jazz concerts and rock shows")
    music_topics = [t for t in topics if t[0] == "music"]
    assert len(music_topics) > 0
    assert music_topics[0][1] > 0  # Should have confidence
    
    # Test arts topic
    topics = tracker._extract_topics("Art exhibitions in galleries")
    arts_topics = [t for t in topics if t[0] == "arts"]
    assert len(arts_topics) > 0

def test_extract_topic_entities():
    """Test topic entity extraction."""
    tracker = TopicTracker()
    
    # Execute
    entities = tracker._extract_topic_entities("Jazz concerts in Amsterdam tonight")
    
    # Assert
    assert "Amsterdam" in entities
    assert "tonight" in entities

# ============================================================================
# TRANSITION HANDLER TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_suggest_transitions_music():
    """Test transition suggestions for music topic."""
    handler = TransitionHandler()
    
    topic_state = TopicState(current_topic="music")
    
    # Execute
    suggestions = await handler.suggest_transitions(
        topic_state=topic_state,
        context={},
        flow_type=FlowType.LINEAR
    )
    
    # Assert
    assert len(suggestions) > 0
    assert any("music" in s.lower() for s in suggestions)

@pytest.mark.asyncio
async def test_suggest_transitions_exploration():
    """Test transition suggestions for exploration flow."""
    handler = TransitionHandler()
    
    topic_state = TopicState(current_topic="arts")
    
    # Execute
    suggestions = await handler.suggest_transitions(
        topic_state=topic_state,
        context={},
        flow_type=FlowType.EXPLORATION
    )
    
    # Assert
    assert len(suggestions) > 0
    assert any("deeper" in s.lower() for s in suggestions)

@pytest.mark.asyncio
async def test_suggest_transitions_branch():
    """Test transition suggestions for branch flow."""
    handler = TransitionHandler()
    
    topic_state = TopicState(
        current_topic="theater",
        previous_topics=["music", "arts"]
    )
    
    # Execute
    suggestions = await handler.suggest_transitions(
        topic_state=topic_state,
        context={},
        flow_type=FlowType.BRANCH
    )
    
    # Assert
    assert len(suggestions) > 0
    assert any("return" in s.lower() for s in suggestions)

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_control_flow_basic(flow_controller, sample_context, sample_conversation_history):
    """Test basic flow control."""
    # Execute
    decision = await flow_controller.control_flow(
        session_id="sess_test",
        user_message="Find jazz concerts",
        context=sample_context,
        conversation_history=sample_conversation_history
    )
    
    # Assert
    assert isinstance(decision, FlowDecision)
    assert decision.flow_type in [FlowType.LINEAR, FlowType.EXPLORATION]
    assert decision.confidence > 0
    assert decision.topic_continuity_score >= 0

@pytest.mark.asyncio
async def test_control_flow_with_clarification(flow_controller, sample_context):
    """Test flow control requiring clarification."""
    # Execute
    decision = await flow_controller.control_flow(
        session_id="sess_test",
        user_message="I want to book that thing",  # Ambiguous
        context=sample_context,
        conversation_history=[]
    )
    
    # Assert
    assert decision.requires_clarification is True
    assert len(decision.clarification_questions) > 0

@pytest.mark.asyncio
async def test_control_flow_error_handling(flow_controller):
    """Test flow control error handling."""
    # Setup - force an error in topic tracking
    with patch.object(flow_controller.topic_tracker, 'track_topic', side_effect=Exception("Test error")):
        # Execute
        decision = await flow_controller.control_flow(
            session_id="sess_test",
            user_message="Test message",
            context={},
            conversation_history=[]
        )
    
    # Assert - should return safe default
    assert decision.flow_type == FlowType.LINEAR
    assert decision.flow_state == FlowState.CONTINUING
    assert decision.confidence == 0.5
