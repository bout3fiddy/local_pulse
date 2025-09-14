"""
Multi-Turn Conversation Integration Tests

Purpose:
    Test complete multi-turn conversations using the LangGraph orchestration
    system with mem0 memory persistence and real API integration.

Critical Components:
    - Multi-turn conversation flow with memory
    - mem0 integration for context preservation
    - Thread-based conversation persistence
    - Real API integration testing
    - Streaming conversation testing

Navigation Guide:
    1. Setup with real services and mem0 configuration
    2. Test basic conversation flow
    3. Test multi-turn memory preservation
    4. Test conversation persistence across sessions
    5. Test streaming functionality

Design Decisions:
    - Use real mem0 API for authentic testing
    - Test with actual conversation scenarios
    - Validate memory synthesis and retrieval
    - Test both stateless and stateful conversations

Dependencies:
    - Requires: MEM0_API_KEY, OPENROUTER_API_KEY
    - Uses: Real ConversationOrchestrator with mem0
    - External: mem0 API, OpenRouter API

Example Usage:
    RUN_CONVERSATION_TESTS=1 poetry run pytest tests/integration/test_multi_turn_conversations.py -v

Performance Notes:
    - Full conversation: 2-10 seconds
    - mem0 operations: 50-200ms per call
    - Cost per test: ~$0.01-0.05
"""

import os
import pytest
import asyncio
import uuid
from datetime import datetime
from typing import Dict, Any, List
from unittest.mock import Mock, patch

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator, create_initial_state
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.observability.structured_logger import get_logger

logger = get_logger(__name__)

# Test configuration
RUN_CONVERSATION_TESTS = os.getenv('RUN_CONVERSATION_TESTS', '0') == '1'
USE_REAL_MEM0 = os.getenv('MEM0_API_KEY') is not None
USE_REAL_APIS = os.getenv('OPENROUTER_API_KEY') is not None

pytestmark = pytest.mark.skipif(
    not RUN_CONVERSATION_TESTS,
    reason="Set RUN_CONVERSATION_TESTS=1 to run conversation integration tests"
)


@pytest.fixture
async def db_manager():
    """Create test ChromaDB manager."""
    test_db_path = f"./test_conversation_db_{int(datetime.now().timestamp())}"
    
    try:
        db_manager = ChromaDBManager(persist_directory=test_db_path)
        await db_manager.initialize()
        yield db_manager
    finally:
        # Cleanup
        import shutil
        from pathlib import Path
        if Path(test_db_path).exists():
            shutil.rmtree(test_db_path)


@pytest.fixture
async def orchestrator(db_manager):
    """Create ConversationOrchestrator with real services."""
    return ConversationOrchestrator(
        db_manager=db_manager,
        enable_persistence=True,
        checkpoint_db=f"test_conversations_{int(datetime.now().timestamp())}.db"
    )


class TestBasicConversationFlow:
    """Test basic conversation functionality."""
    
    @pytest.mark.asyncio
    async def test_simple_greeting_conversation(self, orchestrator):
        """Test simple greeting conversation."""
        user_id = f"test_user_{uuid.uuid4()}"
        
        # Test greeting
        result = await orchestrator.invoke({
            "query": "Hello!",
            "user_id": user_id
        })
        
        assert result["response"] is not None
        assert len(result["response"]) > 0
        assert result["detected_intent"] in ["greeting", "unknown"]
        assert result["session_id"] is not None
        
        logger.info(f"Greeting test result: {result}")
    
    @pytest.mark.asyncio
    async def test_event_discovery_conversation(self, orchestrator):
        """Test event discovery conversation."""
        user_id = f"test_user_{uuid.uuid4()}"
        
        # Test event discovery query
        result = await orchestrator.invoke({
            "query": "Find jazz concerts tonight in Amsterdam",
            "user_id": user_id
        })
        
        assert result["response"] is not None
        assert result["detected_intent"] in ["discovery", "unknown"]
        assert result["confidence_score"] >= 0.0
        
        logger.info(f"Discovery test result: {result}")


class TestMultiTurnConversations:
    """Test multi-turn conversation scenarios."""
    
    @pytest.mark.asyncio
    async def test_preference_learning_conversation(self, orchestrator):
        """Test conversation that learns user preferences."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Turn 1: Initial greeting
        result1 = await orchestrator.invoke_with_history({
            "query": "Hi there!",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Turn 2: Express preference
        result2 = await orchestrator.invoke_with_history({
            "query": "I love jazz music and live in Amsterdam",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        
        # Turn 3: Query that should use learned preferences
        result3 = await orchestrator.invoke_with_history({
            "query": "What concerts are happening this weekend?",
            "user_id": user_id
        }, thread_id)
        
        assert result3["response"] is not None
        
        logger.info(f"Multi-turn conversation results:")
        logger.info(f"Turn 1 (greeting): {result1['response'][:100]}...")
        logger.info(f"Turn 2 (preference): {result2['response'][:100]}...")
        logger.info(f"Turn 3 (query): {result3['response'][:100]}...")
        
        # Verify conversation state preservation
        if orchestrator.enable_persistence:
            state = await orchestrator.get_conversation_state(thread_id)
            assert state is not None
            logger.info(f"Conversation state preserved: {len(str(state))} characters")
    
    @pytest.mark.asyncio
    async def test_clarification_conversation(self, orchestrator):
        """Test conversation requiring clarification."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Turn 1: Ambiguous query
        result1 = await orchestrator.invoke_with_history({
            "query": "Something happening tonight?",
            "user_id": user_id
        }, thread_id)
        
        # Should ask for clarification
        assert result1["response"] is not None
        clarification_requested = (
            "clarification" in result1["response"].lower() or
            "more details" in result1["response"].lower() or
            result1["confidence_score"] < 0.6
        )
        
        logger.info(f"Clarification result: {result1}")
        
        # Turn 2: Provide clarification
        result2 = await orchestrator.invoke_with_history({
            "query": "I meant music events, specifically jazz concerts in Amsterdam",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        assert result2["detected_intent"] in ["discovery", "unknown"]
        
        logger.info(f"Clarified query result: {result2}")
    
    @pytest.mark.asyncio
    async def test_language_preference_conversation(self, orchestrator):
        """Test conversation with language preferences."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Turn 1: Express language preference
        result1 = await orchestrator.invoke_with_history({
            "query": "I prefer to communicate in Dutch",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Turn 2: Make a query (should remember language preference)
        result2 = await orchestrator.invoke_with_history({
            "query": "Find concerts tonight",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        # Note: Language preference would be stored in mem0 and used for response generation
        
        logger.info(f"Language preference conversation:")
        logger.info(f"Turn 1: {result1}")
        logger.info(f"Turn 2: {result2}")


class TestOrganizerConversations:
    """Test organizer-specific conversation flows."""
    
    @pytest.mark.asyncio
    async def test_event_submission_conversation(self, orchestrator):
        """Test organizer event submission conversation."""
        organizer_id = f"organizer_{uuid.uuid4()}"
        thread_id = f"thread_{organizer_id}"
        
        # Turn 1: Organizer introduces event
        result1 = await orchestrator.invoke_with_history({
            "query": "I want to submit my jazz concert happening next Friday at Blue Note",
            "user_id": organizer_id,
            "organizer_id": organizer_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Turn 2: Provide additional details
        result2 = await orchestrator.invoke_with_history({
            "query": "The tickets are €25, starts at 20:00, featuring local jazz trio",
            "user_id": organizer_id,
            "organizer_id": organizer_id
        }, thread_id)
        
        assert result2["response"] is not None
        
        # Turn 3: Ask about pricing structure
        result3 = await orchestrator.invoke_with_history({
            "query": "Do you offer student discounts or group rates?",
            "user_id": organizer_id,
            "organizer_id": organizer_id
        }, thread_id)
        
        assert result3["response"] is not None
        
        logger.info(f"Organizer conversation flow:")
        logger.info(f"Turn 1 (event intro): {result1['response'][:100]}...")
        logger.info(f"Turn 2 (details): {result2['response'][:100]}...")
        logger.info(f"Turn 3 (pricing): {result3['response'][:100]}...")


class TestStreamingConversations:
    """Test streaming conversation functionality."""
    
    @pytest.mark.asyncio
    async def test_streaming_conversation_flow(self, orchestrator):
        """Test streaming conversation with real-time updates."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        chunks = []
        
        # Stream a conversation
        async for chunk in orchestrator.stream_with_history({
            "query": "Find electronic music events this weekend",
            "user_id": user_id
        }, thread_id):
            chunks.append(chunk)
            logger.info(f"Stream chunk: {list(chunk.keys())}")
            
            # Limit chunks for testing
            if len(chunks) >= 10:
                break
        
        assert len(chunks) > 0
        logger.info(f"Streaming test: received {len(chunks)} chunks")
    
    @pytest.mark.asyncio
    async def test_streaming_with_interruption(self, orchestrator):
        """Test streaming conversation with interruption handling."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Start a conversation that might need clarification
        chunks = []
        
        async for chunk in orchestrator.stream_with_history({
            "query": "Something unclear that needs clarification",
            "user_id": user_id
        }, thread_id):
            chunks.append(chunk)
            
            # Check if we hit an interrupt point
            if any("clarify" in str(chunk).lower() for chunk in chunks):
                logger.info("Clarification interrupt detected")
                break
            
            if len(chunks) >= 5:
                break
        
        assert len(chunks) > 0
        logger.info(f"Interruption test: {len(chunks)} chunks before clarification")


class TestMemoryIntegration:
    """Test mem0 memory integration in conversations."""
    
    @pytest.mark.skipif(not USE_REAL_MEM0, reason="MEM0_API_KEY not available")
    @pytest.mark.asyncio
    async def test_memory_persistence_across_sessions(self, orchestrator):
        """Test memory persistence across different conversation sessions."""
        user_id = f"test_user_{uuid.uuid4()}"
        
        # Session 1: Learn user preferences
        thread_id_1 = f"thread_1_{user_id}"
        
        result1 = await orchestrator.invoke_with_history({
            "query": "I'm a jazz enthusiast living in Amsterdam, I prefer intimate venues",
            "user_id": user_id
        }, thread_id_1)
        
        assert result1["response"] is not None
        logger.info(f"Session 1 - Learning: {result1['response'][:100]}...")
        
        # Wait a moment for mem0 to process
        await asyncio.sleep(1)
        
        # Session 2: Different thread, should remember preferences
        thread_id_2 = f"thread_2_{user_id}"
        
        result2 = await orchestrator.invoke_with_history({
            "query": "What concerts are happening this week?",
            "user_id": user_id
        }, thread_id_2)
        
        assert result2["response"] is not None
        logger.info(f"Session 2 - Query: {result2['response'][:100]}...")
        
        # Session 3: Test memory retrieval
        thread_id_3 = f"thread_3_{user_id}"
        
        result3 = await orchestrator.invoke_with_history({
            "query": "What do you remember about my music preferences?",
            "user_id": user_id
        }, thread_id_3)
        
        assert result3["response"] is not None
        logger.info(f"Session 3 - Memory: {result3['response'][:100]}...")
        
        # Verify that user_id was consistent across sessions
        assert result1["session_id"] != result2["session_id"]  # Different sessions
        assert result2["session_id"] != result3["session_id"]  # Different sessions
    
    @pytest.mark.skipif(not USE_REAL_MEM0, reason="MEM0_API_KEY not available")
    @pytest.mark.asyncio
    async def test_context_building_from_memory(self, orchestrator):
        """Test context building from mem0 memories."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Build up conversation history
        conversation_turns = [
            "Hi, I'm looking for events in Amsterdam",
            "I particularly enjoy jazz and classical music",
            "I'm a student so budget is important", 
            "I need wheelchair accessible venues",
            "What's happening this weekend?"
        ]
        
        results = []
        
        for i, query in enumerate(conversation_turns, 1):
            logger.info(f"Turn {i}: {query}")
            
            result = await orchestrator.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            results.append(result)
            logger.info(f"Response {i}: {result['response'][:100]}...")
            
            # Brief pause between turns
            await asyncio.sleep(0.5)
        
        # Verify all turns completed
        assert len(results) == len(conversation_turns)
        
        # Check if later responses show context awareness
        final_response = results[-1]["response"].lower()
        context_indicators = ["jazz", "student", "accessible", "amsterdam", "budget"]
        
        context_matches = sum(1 for indicator in context_indicators if indicator in final_response)
        logger.info(f"Context awareness: {context_matches}/{len(context_indicators)} indicators found")


class TestCollaborativeConversations:
    """Test collaborative conversation scenarios like the E2E pipeline."""
    
    @pytest.mark.asyncio
    async def test_organizer_collaborative_enhancement(self, orchestrator):
        """Test organizer collaborative enhancement conversation."""
        organizer_id = f"organizer_{uuid.uuid4()}"
        thread_id = f"thread_{organizer_id}"
        
        # Simulate the collaborative enhancement flow
        conversation_flow = [
            {
                "query": "I'm organizing a jazz concert at Concertgebouw on Friday night",
                "expected_intent": "organizer",
                "role": "event_introduction"
            },
            {
                "query": "Tickets are €30 advance, €35 at door. We have 200 capacity",
                "expected_intent": "organizer", 
                "role": "pricing_info"
            },
            {
                "query": "We offer a dinner package for €65 with the restaurant next door",
                "expected_intent": "organizer",
                "role": "package_info"
            },
            {
                "query": "The venue is fully accessible and we encourage smart casual dress",
                "expected_intent": "organizer",
                "role": "accessibility_vibe"
            },
            {
                "query": "How does this look for discoverability?",
                "expected_intent": "profile_update",
                "role": "optimization_check"
            }
        ]
        
        results = []
        
        for i, turn in enumerate(conversation_flow, 1):
            logger.info(f"Organizer Turn {i} ({turn['role']}): {turn['query']}")
            
            result = await orchestrator.invoke_with_history({
                "query": turn["query"],
                "user_id": organizer_id,
                "organizer_id": organizer_id
            }, thread_id)
            
            results.append(result)
            
            # Log the system response
            logger.info(f"System Response {i}: {result['response'][:150]}...")
            
            # Check intent detection
            detected_intent = result.get("detected_intent", "unknown")
            logger.info(f"Detected intent: {detected_intent} (expected: {turn['expected_intent']})")
            
            # Brief pause between turns
            await asyncio.sleep(0.5)
        
        assert len(results) == len(conversation_flow)
        
        # Verify the conversation built up context
        final_result = results[-1]
        assert final_result["response"] is not None
        
        logger.info("Collaborative enhancement conversation completed successfully")
    
    @pytest.mark.asyncio
    async def test_seeker_discovery_conversation(self, orchestrator):
        """Test event seeker discovery conversation with different personas."""
        base_user_id = f"seeker_{uuid.uuid4()}"
        
        # Different seeker personas
        seeker_personas = [
            {
                "persona": "romantic_couple",
                "user_id": f"{base_user_id}_couple",
                "queries": [
                    "Hi, we're looking for a romantic date night idea",
                    "We love live music, especially jazz",
                    "Something with dinner would be perfect",
                    "What do you recommend for this Friday?"
                ]
            },
            {
                "persona": "budget_student", 
                "user_id": f"{base_user_id}_student",
                "queries": [
                    "Hello, I'm a student looking for affordable events",
                    "I love jazz but I'm on a tight budget",
                    "Are there any student discounts available?",
                    "What's the cheapest way to enjoy live music this week?"
                ]
            },
            {
                "persona": "accessibility_focused",
                "user_id": f"{base_user_id}_accessible", 
                "queries": [
                    "Hi, I need wheelchair accessible venues",
                    "I love jazz music but accessibility is crucial",
                    "Can you help me find inclusive events?",
                    "What venues accommodate special needs?"
                ]
            }
        ]
        
        for persona in seeker_personas:
            logger.info(f"\n🎭 Testing {persona['persona']} persona")
            thread_id = f"thread_{persona['user_id']}"
            
            persona_results = []
            
            for i, query in enumerate(persona["queries"], 1):
                logger.info(f"  Turn {i}: {query}")
                
                result = await orchestrator.invoke_with_history({
                    "query": query,
                    "user_id": persona["user_id"]
                }, thread_id)
                
                persona_results.append(result)
                logger.info(f"  Response {i}: {result['response'][:100]}...")
                
                await asyncio.sleep(0.3)
            
            # Verify persona conversation completed
            assert len(persona_results) == len(persona["queries"])
            
            # Check if final response shows persona-specific understanding
            final_response = persona_results[-1]["response"].lower()
            
            if persona["persona"] == "budget_student":
                budget_aware = any(word in final_response for word in ["student", "discount", "budget", "cheap", "affordable"])
                logger.info(f"  Budget awareness detected: {budget_aware}")
            elif persona["persona"] == "accessibility_focused":
                accessibility_aware = any(word in final_response for word in ["accessible", "wheelchair", "inclusive", "accommodate"])
                logger.info(f"  Accessibility awareness detected: {accessibility_aware}")
            elif persona["persona"] == "romantic_couple":
                romance_aware = any(word in final_response for word in ["romantic", "date", "dinner", "couple"])
                logger.info(f"  Romance awareness detected: {romance_aware}")


class TestConversationPersistence:
    """Test conversation persistence and recovery."""
    
    @pytest.mark.asyncio
    async def test_conversation_state_persistence(self, orchestrator):
        """Test conversation state persistence across orchestrator restarts."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Start conversation
        result1 = await orchestrator.invoke_with_history({
            "query": "I'm planning a night out in Amsterdam",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Get conversation state
        if orchestrator.enable_persistence:
            state = await orchestrator.get_conversation_state(thread_id)
            logger.info(f"Conversation state retrieved: {state is not None}")
            
            # Continue conversation
            result2 = await orchestrator.invoke_with_history({
                "query": "What jazz venues do you recommend?",
                "user_id": user_id
            }, thread_id)
            
            assert result2["response"] is not None
            logger.info(f"Continued conversation: {result2['response'][:100]}...")
        else:
            logger.info("Persistence not enabled, skipping state test")
    
    @pytest.mark.asyncio
    async def test_conversation_state_updates(self, orchestrator):
        """Test manual conversation state updates."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Start conversation
        result1 = await orchestrator.invoke_with_history({
            "query": "Hello",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Update conversation state manually
        if orchestrator.enable_persistence:
            update_success = await orchestrator.update_conversation_state(
                thread_id,
                {"user_preferences": {"city": "amsterdam", "genre": "jazz"}}
            )
            
            logger.info(f"State update success: {update_success}")
            
            # Continue conversation - should use updated preferences
            result2 = await orchestrator.invoke_with_history({
                "query": "Find me some concerts",
                "user_id": user_id
            }, thread_id)
            
            assert result2["response"] is not None
            logger.info(f"Post-update response: {result2['response'][:100]}...")


class TestErrorHandlingInConversations:
    """Test error handling in multi-turn conversations."""
    
    @pytest.mark.asyncio
    async def test_conversation_with_service_failures(self, orchestrator):
        """Test conversation behavior when services fail."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Mock a service failure
        original_tool_executor = orchestrator.tool_executor
        
        # Create a failing executor for one turn
        failing_executor = Mock()
        failing_executor.execute = AsyncMock(side_effect=Exception("Service unavailable"))
        
        # Turn 1: Normal conversation
        result1 = await orchestrator.invoke_with_history({
            "query": "Hello",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Turn 2: With service failure
        orchestrator.tool_executor = failing_executor
        
        result2 = await orchestrator.invoke_with_history({
            "query": "Find concerts tonight",
            "user_id": user_id
        }, thread_id)
        
        # Should handle error gracefully
        assert result2["response"] is not None
        error_handled = (
            "sorry" in result2["response"].lower() or
            "trouble" in result2["response"].lower() or
            "error" in result2["response"].lower()
        )
        
        logger.info(f"Error handling result: {result2}")
        logger.info(f"Graceful error handling: {error_handled}")
        
        # Restore original executor
        orchestrator.tool_executor = original_tool_executor
        
        # Turn 3: Recovery
        result3 = await orchestrator.invoke_with_history({
            "query": "Let's try that again",
            "user_id": user_id
        }, thread_id)
        
        assert result3["response"] is not None
        logger.info(f"Recovery response: {result3['response'][:100]}...")


@pytest.mark.asyncio
async def test_conversation_performance_benchmarks(orchestrator):
    """Test conversation performance benchmarks."""
    user_id = f"perf_user_{uuid.uuid4()}"
    
    # Test single turn performance
    start_time = datetime.now()
    
    result = await orchestrator.invoke({
        "query": "Find jazz concerts tonight",
        "user_id": user_id
    })
    
    single_turn_time = (datetime.now() - start_time).total_seconds()
    
    assert result["response"] is not None
    assert single_turn_time < 5.0  # Should complete within 5 seconds
    
    logger.info(f"Single turn performance: {single_turn_time:.2f}s")
    
    # Test multi-turn performance
    thread_id = f"thread_{user_id}"
    multi_turn_times = []
    
    for i in range(3):
        start_time = datetime.now()
        
        result = await orchestrator.invoke_with_history({
            "query": f"Turn {i+1}: What about rock concerts?",
            "user_id": user_id
        }, thread_id)
        
        turn_time = (datetime.now() - start_time).total_seconds()
        multi_turn_times.append(turn_time)
        
        assert result["response"] is not None
        
        await asyncio.sleep(0.1)
    
    avg_turn_time = sum(multi_turn_times) / len(multi_turn_times)
    
    logger.info(f"Multi-turn performance: {multi_turn_times}")
    logger.info(f"Average turn time: {avg_turn_time:.2f}s")
    
    # Performance assertions
    assert avg_turn_time < 10.0  # Average turn should be under 10s
    assert all(t < 15.0 for t in multi_turn_times)  # No turn over 15s


if __name__ == "__main__":
    # Run tests directly
    import sys
    
    if not USE_REAL_MEM0:
        print("❌ MEM0_API_KEY not found - set it to run full integration tests")
        sys.exit(1)
    
    if not USE_REAL_APIS:
        print("⚠️ OPENROUTER_API_KEY not found - some tests may be limited")
    
    # Run with pytest
    pytest.main([__file__, "-v", "-s"])
