"""
Conversation Context Tests - Natural Flow and Memory Validation

Purpose:
    Tests for conversation continuity, context preservation, and natural
    multi-turn interactions across different conversation scenarios.

Critical Components:
    - context_preservation: Memory across conversation turns
    - preference_learning: User preference accumulation
    - topic_transitions: Natural topic changes and continuity
    - session_boundaries: Context isolation between sessions

Navigation Guide:
    1. Basic context preservation tests (lines 70-150)
    2. Preference learning and refinement (lines 151-250)
    3. Topic transitions and continuity (lines 251-350)
    4. Session management and boundaries (lines 351-450)

Design Decisions:
    - Test natural conversation patterns, not rigid scripts
    - Focus on user experience continuity
    - Validate preference accumulation over time
    - Test graceful context degradation at boundaries

Dependencies:
    - Used by: Integration test suite, conversation validation
    - Depends on: Session manager, conversation memory
    - External: pytest, mock conversation components

Example Usage:
    pytest tests/integration/test_conversation_context.py -v

Performance Notes:
    - Test execution: <15s for full suite
    - Memory usage: <30MB during testing
    - Context retrieval: <50ms per turn
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from unittest.mock import AsyncMock, patch, Mock


# ============================================================================
# TEST FIXTURES AND HELPERS
# ============================================================================

@pytest.fixture
def mock_conversation_manager():
    """Mock conversation manager with context preservation."""
    manager = Mock()
    
    # Simulate conversation memory storage
    sessions = {}
    
    def create_session(session_id: str, user_preferences: Dict = None):
        sessions[session_id] = {
            "id": session_id,
            "preferences": user_preferences or {},
            "conversation_history": [],
            "context": {},
            "created_at": datetime.now(),
            "last_activity": datetime.now()
        }
        return sessions[session_id]
    
    def add_turn(session_id: str, user_message: str, bot_response: str, extracted_info: Dict = None):
        if session_id in sessions:
            turn = {
                "user_message": user_message,
                "bot_response": bot_response,
                "timestamp": datetime.now(),
                "extracted_info": extracted_info or {}
            }
            sessions[session_id]["conversation_history"].append(turn)
            sessions[session_id]["last_activity"] = datetime.now()
            
            # Update preferences based on extracted info
            if extracted_info:
                sessions[session_id]["preferences"].update(extracted_info.get("preferences", {}))
                sessions[session_id]["context"].update(extracted_info.get("context", {}))
    
    def get_session(session_id: str):
        return sessions.get(session_id)
    
    def get_context(session_id: str):
        session = sessions.get(session_id)
        if session:
            return {
                "preferences": session["preferences"],
                "context": session["context"],
                "recent_topics": [turn["extracted_info"].get("topic") 
                                for turn in session["conversation_history"][-3:] 
                                if turn["extracted_info"].get("topic")],
                "conversation_length": len(session["conversation_history"])
            }
        return {}
    
    manager.create_session = create_session
    manager.add_turn = add_turn
    manager.get_session = get_session
    manager.get_context = get_context
    
    return manager


@pytest.fixture
def mock_preference_extractor():
    """Mock preference extraction from conversation."""
    extractor = Mock()
    
    def extract_preferences(message: str, existing_preferences: Dict = None):
        preferences = existing_preferences or {}
        message_lower = message.lower()
        
        # Extract music preferences
        if "jazz" in message_lower:
            preferences["music_genres"] = preferences.get("music_genres", []) + ["jazz"]
        if "electronic" in message_lower:
            preferences["music_genres"] = preferences.get("music_genres", []) + ["electronic"]
        if "classical" in message_lower:
            preferences["music_genres"] = preferences.get("music_genres", []) + ["classical"]
        
        # Extract price preferences
        if "under €20" in message_lower or "under 20" in message_lower:
            preferences["price_max"] = 20
        if "under €50" in message_lower or "under 50" in message_lower:
            preferences["price_max"] = 50
        
        # Extract location preferences
        if "jordaan" in message_lower:
            preferences["preferred_areas"] = preferences.get("preferred_areas", []) + ["jordaan"]
        if "center" in message_lower or "centrum" in message_lower:
            preferences["preferred_areas"] = preferences.get("preferred_areas", []) + ["center"]
        
        # Extract venue preferences
        if "intimate" in message_lower or "small" in message_lower:
            preferences["venue_size"] = "intimate"
        if "large" in message_lower or "big" in message_lower:
            preferences["venue_size"] = "large"
        
        return preferences
    
    extractor.extract = extract_preferences
    return extractor


# ============================================================================
# BASIC CONTEXT PRESERVATION TESTS
# ============================================================================

def test_single_turn_context_creation(mock_conversation_manager, mock_preference_extractor):
    """Test context creation from first conversation turn."""
    session_id = "test_context_creation"
    session = mock_conversation_manager.create_session(session_id)
    
    user_message = "I love jazz music and prefer intimate venues under €20"
    extracted_preferences = mock_preference_extractor.extract(user_message)
    
    bot_response = "I understand you like jazz music in intimate venues with a budget under €20. Let me find some options for you."
    
    mock_conversation_manager.add_turn(
        session_id, 
        user_message, 
        bot_response,
        {"preferences": extracted_preferences}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    assert "jazz" in context["preferences"].get("music_genres", [])
    assert context["preferences"].get("price_max") == 20
    assert context["preferences"].get("venue_size") == "intimate"
    assert context["conversation_length"] == 1


def test_multi_turn_context_accumulation(mock_conversation_manager, mock_preference_extractor):
    """Test context accumulation across multiple turns."""
    session_id = "test_context_accumulation"
    session = mock_conversation_manager.create_session(session_id)
    
    # Turn 1: Initial preferences
    user_message1 = "I like jazz music"
    prefs1 = mock_preference_extractor.extract(user_message1)
    mock_conversation_manager.add_turn(
        session_id, 
        user_message1, 
        "Great! I'll look for jazz events.",
        {"preferences": prefs1}
    )
    
    # Turn 2: Add location preference
    user_message2 = "Something in the Jordaan area"
    existing_prefs = mock_conversation_manager.get_context(session_id)["preferences"]
    prefs2 = mock_preference_extractor.extract(user_message2, existing_prefs)
    mock_conversation_manager.add_turn(
        session_id,
        user_message2,
        "Looking for jazz events in the Jordaan area.",
        {"preferences": prefs2}
    )
    
    # Turn 3: Add budget constraint
    user_message3 = "Under €20 please"
    existing_prefs = mock_conversation_manager.get_context(session_id)["preferences"]
    prefs3 = mock_preference_extractor.extract(user_message3, existing_prefs)
    mock_conversation_manager.add_turn(
        session_id,
        user_message3,
        "Found jazz events in Jordaan under €20.",
        {"preferences": prefs3}
    )
    
    final_context = mock_conversation_manager.get_context(session_id)
    
    assert "jazz" in final_context["preferences"].get("music_genres", [])
    assert "jordaan" in final_context["preferences"].get("preferred_areas", [])
    assert final_context["preferences"].get("price_max") == 20
    assert final_context["conversation_length"] == 3


def test_context_retrieval_consistency(mock_conversation_manager):
    """Test that context retrieval is consistent across calls."""
    session_id = "test_context_consistency"
    session = mock_conversation_manager.create_session(session_id, {
        "music_genres": ["jazz", "electronic"],
        "price_max": 30
    })
    
    mock_conversation_manager.add_turn(
        session_id,
        "What's happening tonight?",
        "Based on your preferences for jazz and electronic music under €30...",
        {"context": {"current_query": "tonight_events"}}
    )
    
    # Multiple retrievals should be consistent
    context1 = mock_conversation_manager.get_context(session_id)
    context2 = mock_conversation_manager.get_context(session_id)
    context3 = mock_conversation_manager.get_context(session_id)
    
    assert context1 == context2 == context3
    assert context1["preferences"]["music_genres"] == ["jazz", "electronic"]
    assert context1["preferences"]["price_max"] == 30
    assert context1["context"]["current_query"] == "tonight_events"


# ============================================================================
# PREFERENCE LEARNING AND REFINEMENT TESTS
# ============================================================================

def test_preference_refinement_over_time(mock_conversation_manager, mock_preference_extractor):
    """Test that preferences are refined, not just accumulated."""
    session_id = "test_preference_refinement"
    session = mock_conversation_manager.create_session(session_id)
    
    # Initial broad preference
    user_message1 = "I like music events"
    prefs1 = {"music_genres": ["general"]}
    mock_conversation_manager.add_turn(
        session_id, user_message1, "Looking for music events.", 
        {"preferences": prefs1}
    )
    
    # More specific preference
    user_message2 = "Actually, I prefer jazz specifically"
    existing_prefs = mock_conversation_manager.get_context(session_id)["preferences"]
    prefs2 = mock_preference_extractor.extract(user_message2, existing_prefs)
    mock_conversation_manager.add_turn(
        session_id, user_message2, "Focusing on jazz events.",
        {"preferences": prefs2}
    )
    
    # Even more specific
    user_message3 = "Especially intimate jazz venues"
    existing_prefs = mock_conversation_manager.get_context(session_id)["preferences"]
    prefs3 = mock_preference_extractor.extract(user_message3, existing_prefs)
    prefs3["venue_size"] = "intimate"  # Simulate extraction
    mock_conversation_manager.add_turn(
        session_id, user_message3, "Looking for intimate jazz venues.",
        {"preferences": prefs3}
    )
    
    final_context = mock_conversation_manager.get_context(session_id)
    
    # Should have refined preferences
    assert "jazz" in final_context["preferences"].get("music_genres", [])
    assert final_context["preferences"].get("venue_size") == "intimate"
    assert final_context["conversation_length"] == 3


def test_conflicting_preference_resolution(mock_conversation_manager):
    """Test handling of conflicting preferences."""
    session_id = "test_preference_conflicts"
    session = mock_conversation_manager.create_session(session_id)
    
    # Initial preference
    mock_conversation_manager.add_turn(
        session_id,
        "I like large venues",
        "Looking for large venues.",
        {"preferences": {"venue_size": "large"}}
    )
    
    # Conflicting preference
    mock_conversation_manager.add_turn(
        session_id,
        "Actually, I prefer intimate settings",
        "Updated to intimate venues.",
        {"preferences": {"venue_size": "intimate"}}  # Should override
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Latest preference should win
    assert context["preferences"]["venue_size"] == "intimate"


def test_implicit_vs_explicit_preferences(mock_conversation_manager):
    """Test handling of implicit vs explicit preference signals."""
    session_id = "test_implicit_explicit"
    session = mock_conversation_manager.create_session(session_id)
    
    # Explicit preference
    mock_conversation_manager.add_turn(
        session_id,
        "I want jazz events under €25",
        "Looking for jazz under €25.",
        {"preferences": {"music_genres": ["jazz"], "price_max": 25, "preference_type": "explicit"}}
    )
    
    # Implicit preference (user shows interest)
    mock_conversation_manager.add_turn(
        session_id,
        "Tell me more about that venue in Jordaan",
        "Here's more about the Jordaan venue.",
        {"preferences": {"preferred_areas": ["jordaan"], "preference_type": "implicit"}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Both explicit and implicit preferences should be preserved
    assert "jazz" in context["preferences"]["music_genres"]
    assert context["preferences"]["price_max"] == 25
    assert "jordaan" in context["preferences"]["preferred_areas"]


# ============================================================================
# TOPIC TRANSITIONS AND CONTINUITY TESTS
# ============================================================================

def test_natural_topic_transitions(mock_conversation_manager):
    """Test natural topic transitions within conversation."""
    session_id = "test_topic_transitions"
    session = mock_conversation_manager.create_session(session_id)
    
    # Topic 1: Event search
    mock_conversation_manager.add_turn(
        session_id,
        "What jazz events are happening tonight?",
        "I found 3 jazz events tonight.",
        {"context": {"topic": "event_search", "query_type": "tonight_events"}}
    )
    
    # Topic transition: Venue details
    mock_conversation_manager.add_turn(
        session_id,
        "Tell me more about the venue at Paradiso",
        "Paradiso is a historic venue in Amsterdam...",
        {"context": {"topic": "venue_details", "venue": "paradiso", "previous_topic": "event_search"}}
    )
    
    # Topic transition: Booking information
    mock_conversation_manager.add_turn(
        session_id,
        "How can I get tickets?",
        "You can book tickets online or at the door...",
        {"context": {"topic": "booking_info", "venue": "paradiso", "previous_topic": "venue_details"}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    assert "event_search" in context["recent_topics"]
    assert "venue_details" in context["recent_topics"] 
    assert "booking_info" in context["recent_topics"]
    assert context["conversation_length"] == 3


def test_topic_context_preservation(mock_conversation_manager):
    """Test that topic context is preserved across transitions."""
    session_id = "test_topic_context"
    session = mock_conversation_manager.create_session(session_id)
    
    # Establish context
    mock_conversation_manager.add_turn(
        session_id,
        "I'm looking for electronic music events this weekend",
        "Found electronic events this weekend.",
        {"context": {"topic": "event_search", "genre": "electronic", "timeframe": "weekend"}}
    )
    
    # Reference previous context
    mock_conversation_manager.add_turn(
        session_id,
        "What about the prices for those events?",
        "The electronic events this weekend range from €15-40.",
        {"context": {"topic": "pricing", "genre": "electronic", "timeframe": "weekend", "referring_to": "previous_search"}}
    )
    
    # Further reference
    mock_conversation_manager.add_turn(
        session_id,
        "Are any of them suitable for beginners?",
        "Yes, the Saturday event at Melkweg is beginner-friendly.",
        {"context": {"topic": "event_suitability", "genre": "electronic", "timeframe": "weekend", "referring_to": "previous_search"}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Context should be maintained across topic transitions
    assert context["context"]["genre"] == "electronic"
    assert context["context"]["timeframe"] == "weekend"
    assert context["conversation_length"] == 3


def test_topic_return_and_continuation(mock_conversation_manager):
    """Test returning to previous topics and continuing conversation."""
    session_id = "test_topic_return"
    session = mock_conversation_manager.create_session(session_id)
    
    # Topic A: Jazz events
    mock_conversation_manager.add_turn(
        session_id,
        "Find jazz events for tonight",
        "Found 2 jazz events tonight.",
        {"context": {"topic": "jazz_search", "timeframe": "tonight"}}
    )
    
    # Topic B: Venue question
    mock_conversation_manager.add_turn(
        session_id,
        "What's the capacity of Café Alto?",
        "Café Alto has a capacity of 80 people.",
        {"context": {"topic": "venue_info", "venue": "cafe_alto"}}
    )
    
    # Return to Topic A
    mock_conversation_manager.add_turn(
        session_id,
        "Back to those jazz events - what time do they start?",
        "The jazz events tonight start at 21:00 and 21:30.",
        {"context": {"topic": "jazz_search", "timeframe": "tonight", "detail": "start_times", "returning_to_topic": True}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Should handle topic returns gracefully
    assert context["context"]["topic"] == "jazz_search"
    assert context["context"]["returning_to_topic"] is True
    assert context["conversation_length"] == 3


# ============================================================================
# SESSION MANAGEMENT AND BOUNDARIES TESTS
# ============================================================================

def test_session_isolation(mock_conversation_manager):
    """Test that different sessions maintain separate contexts."""
    # Session 1: Jazz lover
    session1_id = "user_jazz_lover"
    session1 = mock_conversation_manager.create_session(session1_id)
    mock_conversation_manager.add_turn(
        session1_id,
        "I love jazz music in intimate venues",
        "Looking for intimate jazz venues.",
        {"preferences": {"music_genres": ["jazz"], "venue_size": "intimate"}}
    )
    
    # Session 2: Electronic music fan
    session2_id = "user_electronic_fan"
    session2 = mock_conversation_manager.create_session(session2_id)
    mock_conversation_manager.add_turn(
        session2_id,
        "I want electronic music festivals",
        "Looking for electronic festivals.",
        {"preferences": {"music_genres": ["electronic"], "venue_size": "large"}}
    )
    
    # Verify isolation
    context1 = mock_conversation_manager.get_context(session1_id)
    context2 = mock_conversation_manager.get_context(session2_id)
    
    assert "jazz" in context1["preferences"]["music_genres"]
    assert context1["preferences"]["venue_size"] == "intimate"
    
    assert "electronic" in context2["preferences"]["music_genres"]
    assert context2["preferences"]["venue_size"] == "large"
    
    # Sessions should not interfere with each other
    assert context1["preferences"] != context2["preferences"]


def test_session_expiry_and_cleanup(mock_conversation_manager):
    """Test session expiry and context cleanup."""
    session_id = "test_session_expiry"
    session = mock_conversation_manager.create_session(session_id)
    
    # Add some conversation
    mock_conversation_manager.add_turn(
        session_id,
        "Find events for tonight",
        "Looking for tonight's events.",
        {"context": {"query": "tonight_events"}}
    )
    
    # Simulate session expiry by checking last activity
    session_data = mock_conversation_manager.get_session(session_id)
    old_time = datetime.now() - timedelta(hours=2)
    session_data["last_activity"] = old_time
    
    # Mock cleanup logic
    def is_session_expired(session_data, max_idle_time=timedelta(hours=1)):
        return datetime.now() - session_data["last_activity"] > max_idle_time
    
    assert is_session_expired(session_data) is True
    
    # Context should still be retrievable until cleanup
    context = mock_conversation_manager.get_context(session_id)
    assert context is not None


def test_session_resumption_after_gap(mock_conversation_manager):
    """Test session resumption after a time gap."""
    session_id = "test_session_resumption"
    session = mock_conversation_manager.create_session(session_id)
    
    # Initial conversation
    mock_conversation_manager.add_turn(
        session_id,
        "I'm looking for jazz events",
        "Found jazz events for you.",
        {"preferences": {"music_genres": ["jazz"]}, "context": {"search_type": "jazz_events"}}
    )
    
    # Simulate time gap
    session_data = mock_conversation_manager.get_session(session_id)
    session_data["last_activity"] = datetime.now() - timedelta(minutes=30)
    
    # Resume conversation
    mock_conversation_manager.add_turn(
        session_id,
        "What about tomorrow's events?",
        "Here are jazz events for tomorrow based on your preferences.",
        {"context": {"search_type": "jazz_events", "timeframe": "tomorrow", "resumed_session": True}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Preferences should be maintained
    assert "jazz" in context["preferences"]["music_genres"]
    assert context["context"]["resumed_session"] is True
    assert context["conversation_length"] == 2


# ============================================================================
# CONVERSATION MEMORY LIMITS AND DEGRADATION TESTS
# ============================================================================

def test_conversation_memory_limits(mock_conversation_manager):
    """Test conversation memory limits and graceful degradation."""
    session_id = "test_memory_limits"
    session = mock_conversation_manager.create_session(session_id)
    
    # Simulate a long conversation
    for i in range(20):
        mock_conversation_manager.add_turn(
            session_id,
            f"Message {i}: Tell me about event {i}",
            f"Response {i}: Here's information about event {i}",
            {"context": {"turn_number": i, "topic": f"event_{i}"}}
        )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Should have all 20 turns
    assert context["conversation_length"] == 20
    
    # Recent topics should be limited (last 3 in our implementation)
    assert len(context["recent_topics"]) <= 3
    assert f"event_19" in context["recent_topics"]  # Most recent should be included


def test_context_compression_and_summarization(mock_conversation_manager):
    """Test context compression for long conversations."""
    session_id = "test_context_compression"
    session = mock_conversation_manager.create_session(session_id)
    
    # Build up preferences over many turns
    preferences = {"music_genres": []}
    
    for genre in ["jazz", "electronic", "classical", "rock", "blues", "reggae", "pop", "hip-hop"]:
        preferences["music_genres"].append(genre)
        mock_conversation_manager.add_turn(
            session_id,
            f"I also like {genre} music",
            f"Added {genre} to your preferences.",
            {"preferences": preferences.copy()}
        )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # All preferences should be maintained despite many turns
    assert len(context["preferences"]["music_genres"]) == 8
    assert "jazz" in context["preferences"]["music_genres"]
    assert "hip-hop" in context["preferences"]["music_genres"]


# ============================================================================
# ERROR HANDLING AND RECOVERY TESTS
# ============================================================================

def test_context_recovery_after_error(mock_conversation_manager):
    """Test context recovery after conversation errors."""
    session_id = "test_context_recovery"
    session = mock_conversation_manager.create_session(session_id)
    
    # Normal conversation
    mock_conversation_manager.add_turn(
        session_id,
        "I like jazz music",
        "Great! Looking for jazz events.",
        {"preferences": {"music_genres": ["jazz"]}}
    )
    
    # Simulate error turn (but context should be preserved)
    mock_conversation_manager.add_turn(
        session_id,
        "Some garbled input !@#$%",
        "I didn't understand that. Can you rephrase?",
        {"context": {"error": "parsing_failed", "error_recovery": True}}
    )
    
    # Recovery turn
    mock_conversation_manager.add_turn(
        session_id,
        "Show me jazz events for tonight",
        "Here are jazz events for tonight.",
        {"context": {"recovered": True, "query": "tonight_jazz"}}
    )
    
    context = mock_conversation_manager.get_context(session_id)
    
    # Preferences should be preserved through error
    assert "jazz" in context["preferences"]["music_genres"]
    assert context["context"]["recovered"] is True
    assert context["conversation_length"] == 3


def test_partial_context_loss_handling(mock_conversation_manager):
    """Test handling of partial context loss."""
    session_id = "test_partial_context_loss"
    session = mock_conversation_manager.create_session(session_id, {
        "music_genres": ["jazz", "electronic"],
        "price_max": 30
    })
    
    # Normal turn
    mock_conversation_manager.add_turn(
        session_id,
        "What's happening tonight?",
        "Looking for events tonight.",
        {"context": {"query": "tonight_events"}}
    )
    
    # Simulate partial context loss (preferences intact, context lost)
    session_data = mock_conversation_manager.get_session(session_id)
    session_data["context"] = {}  # Simulate context loss
    
    # System should still function with available preferences
    context = mock_conversation_manager.get_context(session_id)
    
    assert "jazz" in context["preferences"]["music_genres"]
    assert context["preferences"]["price_max"] == 30
    # Context might be empty but preferences preserved
    assert isinstance(context["context"], dict)


# ============================================================================
# PERFORMANCE AND SCALABILITY TESTS
# ============================================================================

def test_context_retrieval_performance(mock_conversation_manager):
    """Test context retrieval performance with large conversation history."""
    import time
    
    session_id = "test_context_performance"
    session = mock_conversation_manager.create_session(session_id)
    
    # Build large conversation history
    for i in range(100):
        mock_conversation_manager.add_turn(
            session_id,
            f"Turn {i} message",
            f"Turn {i} response",
            {"context": {"turn": i}}
        )
    
    # Measure context retrieval performance
    start_time = time.time()
    context = mock_conversation_manager.get_context(session_id)
    retrieval_time = time.time() - start_time
    
    # Should retrieve context quickly even with large history
    assert retrieval_time < 0.1, f"Context retrieval too slow: {retrieval_time:.3f}s"
    assert context["conversation_length"] == 100


def test_concurrent_session_handling(mock_conversation_manager):
    """Test handling of multiple concurrent sessions."""
    import threading
    import time
    
    def create_and_use_session(session_id, results):
        try:
            session = mock_conversation_manager.create_session(session_id)
            
            for i in range(10):
                mock_conversation_manager.add_turn(
                    session_id,
                    f"Message {i}",
                    f"Response {i}",
                    {"context": {"turn": i}}
                )
            
            context = mock_conversation_manager.get_context(session_id)
            results[session_id] = context["conversation_length"]
        except Exception as e:
            results[session_id] = f"Error: {e}"
    
    # Create multiple concurrent sessions
    threads = []
    results = {}
    
    for i in range(5):
        session_id = f"concurrent_session_{i}"
        thread = threading.Thread(target=create_and_use_session, args=(session_id, results))
        threads.append(thread)
        thread.start()
    
    # Wait for all threads to complete
    for thread in threads:
        thread.join()
    
    # All sessions should complete successfully
    for session_id, result in results.items():
        assert result == 10, f"Session {session_id} failed: {result}"
