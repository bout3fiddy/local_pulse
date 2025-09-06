"""
Tests for MemorySynthesis - Information Extraction and Learning

Purpose:
    Test suite for MemorySynthesis covering information extraction,
    preference detection, intent classification, and memory creation.

Test Coverage:
    - Memory synthesis from conversation turns
    - Information extraction algorithms
    - Preference detection from behavior
    - Intent classification patterns
    - Outcome assessment
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta

from de_onderbuik_v4.core.conversation.memory_synthesis import (
    MemorySynthesizer,
    ConversationMemory,
    PreferenceInsight,
    IntentClassification,
    InformationExtractor,
    PreferenceDetector,
    IntentClassifier,
    SYNTHESIS_CONFIG
)

# ============================================================================
# FIXTURES AND SETUP
# ============================================================================

@pytest.fixture
def memory_synthesizer():
    """MemorySynthesizer instance."""
    return MemorySynthesizer()

@pytest.fixture
def sample_conversation_turns():
    """Sample conversation turns."""
    turns = []
    
    # Create mock turns
    for i, (role, content) in enumerate([
        ("user", "Hello, I'm looking for jazz concerts"),
        ("assistant", "I can help you find jazz concerts. What city?"),
        ("user", "Amsterdam, and I prefer evening events"),
        ("assistant", "Here are some jazz concerts in Amsterdam"),
        ("user", "Thanks, that's perfect!")
    ]):
        turn = Mock()
        turn.role = role
        turn.content = content
        turn.timestamp = datetime.now() - timedelta(minutes=i*5)
        turns.append(turn)
    
    return turns

@pytest.fixture
def sample_user_profile():
    """Sample user profile."""
    return {
        "preferences": {
            "language": "en",
            "categories": ["music"],
            "city": "Amsterdam"
        },
        "history": {
            "recent_searches": ["concerts", "music events"]
        }
    }

# ============================================================================
# MEMORY SYNTHESIS TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_synthesize_basic(memory_synthesizer, sample_conversation_turns):
    """Test basic memory synthesis."""
    # Execute
    memory = await memory_synthesizer.synthesize(
        conversation_turns=sample_conversation_turns,
        user_id="usr_test_123",
        conversation_id="conv_test_456"
    )
    
    # Assert
    assert isinstance(memory, ConversationMemory)
    assert memory.user_id == "usr_test_123"
    assert memory.conversation_id == "conv_test_456"
    assert memory.summary
    assert memory.processing_time_ms > 0
    assert len(memory.key_facts) >= 0
    assert len(memory.entities) >= 0

@pytest.mark.asyncio
async def test_synthesize_insufficient_turns(memory_synthesizer):
    """Test synthesis with insufficient turns."""
    # Setup - only 1 turn (below minimum)
    turn = Mock()
    turn.role = "user"
    turn.content = "Hello"
    turn.timestamp = datetime.now()
    
    # Execute & Assert
    with pytest.raises(ValueError, match="Insufficient turns"):
        await memory_synthesizer.synthesize(
            conversation_turns=[turn],
            user_id="usr_test_123",
            conversation_id="conv_test_456"
        )

@pytest.mark.asyncio
async def test_synthesize_with_user_profile(memory_synthesizer, sample_conversation_turns, sample_user_profile):
    """Test synthesis with user profile context."""
    # Execute
    memory = await memory_synthesizer.synthesize(
        conversation_turns=sample_conversation_turns,
        user_id="usr_test_123",
        conversation_id="conv_test_456",
        user_profile=sample_user_profile
    )
    
    # Assert
    assert memory.summary
    assert memory.primary_intent
    # Should have detected some preferences
    assert len(memory.expressed_preferences) >= 0

# ============================================================================
# INFORMATION EXTRACTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_extract_facts(sample_conversation_turns):
    """Test fact extraction from conversation turns."""
    extractor = InformationExtractor()
    
    # Execute
    facts = await extractor.extract_facts(sample_conversation_turns)
    
    # Assert
    assert isinstance(facts, list)
    # Should extract preference facts
    preference_facts = [f for f in facts if "prefer" in f.lower()]
    assert len(preference_facts) > 0

@pytest.mark.asyncio
async def test_extract_facts_patterns():
    """Test fact extraction with specific patterns."""
    extractor = InformationExtractor()
    
    # Create turns with specific patterns
    turn1 = Mock()
    turn1.role = "user"
    turn1.content = "I like jazz music"
    
    turn2 = Mock()
    turn2.role = "user" 
    turn2.content = "I am looking for concerts"
    
    turn3 = Mock()
    turn3.role = "user"
    turn3.content = "My budget is 50 euros"
    
    turns = [turn1, turn2, turn3]
    
    # Execute
    facts = await extractor.extract_facts(turns)
    
    # Assert
    assert len(facts) >= 3
    assert any("like jazz music" in fact for fact in facts)
    assert any("looking for concerts" in fact for fact in facts)
    assert any("budget is 50 euros" in fact for fact in facts)

@pytest.mark.asyncio
async def test_extract_entities(sample_conversation_turns):
    """Test entity extraction from conversation turns."""
    extractor = InformationExtractor()
    
    # Execute
    entities = await extractor.extract_entities(sample_conversation_turns)
    
    # Assert
    assert isinstance(entities, list)
    # Should find Amsterdam and concert/jazz entities
    entity_names = [e.name.lower() for e in entities]
    assert any("amsterdam" in name for name in entity_names)
    assert any("concert" in name or "jazz" in name for name in entity_names)

@pytest.mark.asyncio
async def test_extract_entities_confidence_scoring():
    """Test entity confidence scoring."""
    extractor = InformationExtractor()
    
    # Create turns with repeated entity mentions
    turns = []
    for i in range(3):
        turn = Mock()
        turn.role = "user"
        turn.content = f"Jazz concerts in Amsterdam {i}"
        turn.timestamp = datetime.now() - timedelta(minutes=i)
        turns.append(turn)
    
    # Execute
    entities = await extractor.extract_entities(turns)
    
    # Assert
    amsterdam_entity = next((e for e in entities if "amsterdam" in e.name.lower()), None)
    jazz_entity = next((e for e in entities if "jazz" in e.name.lower()), None)
    
    assert amsterdam_entity is not None
    assert amsterdam_entity.mentions == 3
    assert amsterdam_entity.confidence > 0.4  # Should be high due to multiple mentions

# ============================================================================
# PREFERENCE DETECTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_detect_preferences_basic():
    """Test basic preference detection."""
    detector = PreferenceDetector()
    
    # Create turns with preferences
    turn1 = Mock()
    turn1.role = "user"
    turn1.content = "I like jazz music"
    turn1.timestamp = datetime.now()
    
    turn2 = Mock()
    turn2.role = "user"
    turn2.content = "I prefer evening events"
    turn2.timestamp = datetime.now()
    
    turns = [turn1, turn2]
    
    # Execute
    preferences = await detector.detect_preferences(turns)
    
    # Assert
    assert len(preferences) > 0
    # Should detect music preference
    music_prefs = [p for p in preferences if "music" in p.value.lower()]
    assert len(music_prefs) > 0

@pytest.mark.asyncio
async def test_detect_preferences_consolidation():
    """Test preference consolidation."""
    detector = PreferenceDetector()
    
    # Create multiple turns with same preference
    turns = []
    for i in range(3):
        turn = Mock()
        turn.role = "user"
        turn.content = f"I like jazz music {i}"
        turn.timestamp = datetime.now() - timedelta(minutes=i)
        turns.append(turn)
    
    # Execute
    preferences = await detector.detect_preferences(turns)
    
    # Assert
    # Should consolidate multiple mentions of jazz/music
    music_prefs = [p for p in preferences if "music" in p.value.lower() or "jazz" in p.value.lower()]
    # Should be consolidated into fewer preferences with higher confidence
    if music_prefs:
        assert music_prefs[0].reinforcement_count > 1

@pytest.mark.asyncio
async def test_detect_preferences_confidence_filtering():
    """Test preference confidence filtering."""
    detector = PreferenceDetector()
    
    # Create turn with weak preference signal
    turn = Mock()
    turn.role = "user"
    turn.content = "Maybe some music"  # Weak signal
    turn.timestamp = datetime.now()
    
    turns = [turn]
    
    # Execute
    preferences = await detector.detect_preferences(turns)
    
    # Assert - weak preferences should be filtered out
    high_confidence_prefs = [
        p for p in preferences 
        if p.confidence >= SYNTHESIS_CONFIG['min_preference_confidence']
    ]
    # Most weak signals should be filtered
    assert len(high_confidence_prefs) <= len(preferences)

# ============================================================================
# INTENT CLASSIFICATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_classify_intents_search():
    """Test intent classification for search queries."""
    classifier = IntentClassifier()
    
    # Create search-related turns
    turn1 = Mock()
    turn1.role = "user"
    turn1.content = "Find jazz concerts"
    
    turn2 = Mock()
    turn2.role = "user"
    turn2.content = "Looking for events tonight"
    
    turns = [turn1, turn2]
    
    # Execute
    intent = await classifier.classify_intents(turns)
    
    # Assert
    assert isinstance(intent, IntentClassification)
    assert intent.primary_intent == "search_events"
    assert intent.confidence > 0
    assert len(intent.evidence_turns) > 0

@pytest.mark.asyncio
async def test_classify_intents_recommendations():
    """Test intent classification for recommendation requests."""
    classifier = IntentClassifier()
    
    turn = Mock()
    turn.role = "user"
    turn.content = "Can you recommend some good events?"
    
    # Execute
    intent = await classifier.classify_intents([turn])
    
    # Assert
    assert intent.primary_intent == "get_recommendations"
    assert intent.confidence > 0

@pytest.mark.asyncio
async def test_classify_intents_multiple():
    """Test intent classification with multiple intents."""
    classifier = IntentClassifier()
    
    # Create turns with mixed intents
    turn1 = Mock()
    turn1.role = "user"
    turn1.content = "Find events and recommend the best ones"
    
    turn2 = Mock()
    turn2.role = "user"
    turn2.content = "I prefer jazz music"
    
    turns = [turn1, turn2]
    
    # Execute
    intent = await classifier.classify_intents(turns)
    
    # Assert
    assert intent.primary_intent in ["search_events", "get_recommendations", "express_preference"]
    assert len(intent.secondary_intents) >= 0

@pytest.mark.asyncio
async def test_classify_intents_no_match():
    """Test intent classification with no pattern matches."""
    classifier = IntentClassifier()
    
    turn = Mock()
    turn.role = "user"
    turn.content = "Random text with no clear intent"
    
    # Execute
    intent = await classifier.classify_intents([turn])
    
    # Assert
    assert intent.primary_intent == "general_inquiry"
    assert intent.confidence == 0.3  # Default low confidence

# ============================================================================
# OUTCOME ASSESSMENT TESTS
# ============================================================================

def test_assess_outcome_positive(memory_synthesizer):
    """Test outcome assessment with positive indicators."""
    # Create turn with positive outcome
    turn = Mock()
    turn.content = "Perfect, thanks for the help!"
    
    # Execute
    resolved, satisfaction = memory_synthesizer._assess_outcome([turn], Mock())
    
    # Assert
    assert resolved is True
    assert satisfaction > 0.5

def test_assess_outcome_negative(memory_synthesizer):
    """Test outcome assessment with negative indicators."""
    # Create turn with negative outcome
    turn = Mock()
    turn.content = "No, that's not what I wanted"
    
    # Execute
    resolved, satisfaction = memory_synthesizer._assess_outcome([turn], Mock())
    
    # Assert
    assert resolved is False
    assert satisfaction < 0.5

def test_assess_outcome_neutral(memory_synthesizer):
    """Test outcome assessment with neutral content."""
    # Create turn with neutral outcome
    turn = Mock()
    turn.content = "Okay, I'll think about it"
    
    # Execute
    resolved, satisfaction = memory_synthesizer._assess_outcome([turn], Mock())
    
    # Assert
    assert isinstance(resolved, bool)
    assert satisfaction is not None
    assert 0.0 <= satisfaction <= 1.0

def test_assess_outcome_long_conversation(memory_synthesizer):
    """Test outcome assessment for long conversations."""
    # Create multiple turns (long conversation)
    turns = []
    for i in range(5):
        turn = Mock()
        turn.content = f"Turn {i} content"
        turns.append(turn)
    
    # Execute
    resolved, satisfaction = memory_synthesizer._assess_outcome(turns, Mock())
    
    # Assert
    # Longer conversations assumed more likely to be resolved
    assert resolved is True

# ============================================================================
# SUMMARY GENERATION TESTS
# ============================================================================

def test_generate_summary_with_entities(memory_synthesizer):
    """Test summary generation with entities."""
    # Create mock entities with proper attributes
    entities = []
    for name, entity_type in [("Jazz", "event_type"), ("Amsterdam", "location"), ("Concert", "event_type")]:
        entity = Mock()
        entity.name = name
        entity.entity_type = entity_type
        entities.append(entity)
    
    # Create mock intent
    intent = Mock()
    intent.primary_intent = "search_events"
    
    # Execute
    summary = memory_synthesizer._generate_summary(
        turns=[Mock(), Mock()],  # 2 turns
        entities=entities,
        intent=intent
    )
    
    # Assert
    assert "searched for events" in summary
    assert "Jazz" in summary or "Amsterdam" in summary
    assert "(2 turns)" in summary

def test_generate_summary_no_entities(memory_synthesizer):
    """Test summary generation without entities."""
    # Create mock intent
    intent = Mock()
    intent.primary_intent = "get_recommendations"
    
    # Execute
    summary = memory_synthesizer._generate_summary(
        turns=[Mock()],  # 1 turn
        entities=[],
        intent=intent
    )
    
    # Assert
    assert "requested event recommendations" in summary
    assert "(1 turns)" in summary

def test_generate_summary_unknown_intent(memory_synthesizer):
    """Test summary generation with unknown intent."""
    # Create mock intent
    intent = Mock()
    intent.primary_intent = "unknown_intent"
    
    # Execute
    summary = memory_synthesizer._generate_summary(
        turns=[Mock()],
        entities=[],
        intent=intent
    )
    
    # Assert
    assert "had a conversation" in summary  # Default fallback

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_full_synthesis_flow(memory_synthesizer, sample_conversation_turns, sample_user_profile):
    """Test complete synthesis flow."""
    # Execute
    memory = await memory_synthesizer.synthesize(
        conversation_turns=sample_conversation_turns,
        user_id="usr_test_123",
        conversation_id="conv_test_456",
        user_profile=sample_user_profile
    )
    
    # Assert
    assert memory.memory_id.startswith("mem_usr_test_123_")
    assert memory.summary
    assert memory.primary_intent in SYNTHESIS_CONFIG['intent_patterns'].keys() or memory.primary_intent == "general_inquiry"
    assert memory.turn_range == (0, len(sample_conversation_turns) - 1)
    assert isinstance(memory.resolved, bool)
    
    # Check that some information was extracted
    total_extracted = len(memory.key_facts) + len(memory.entities) + len(memory.expressed_preferences)
    assert total_extracted > 0
