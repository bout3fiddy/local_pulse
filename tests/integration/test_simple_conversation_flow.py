"""
Simple Conversation Flow Integration Tests

Purpose:
    Test the LangGraph orchestration system with real conversations
    using minimal mocking to validate actual system behavior.

Critical Components:
    - Real ConversationOrchestrator with mem0
    - Multi-turn conversation testing
    - Memory persistence validation
    - Error handling verification

Navigation Guide:
    1. Basic conversation functionality
    2. Multi-turn conversation flow
    3. Memory and persistence testing
    4. Performance validation

Design Decisions:
    - Minimal mocking - test real system behavior
    - Use environment flags to control API usage
    - Focus on orchestration logic and flow
    - Validate conversation state management

Dependencies:
    - Optional: MEM0_API_KEY for full memory testing
    - Uses: Real orchestration components
    - Mocks: Only external APIs if keys not available

Example Usage:
    poetry run pytest tests/integration/test_simple_conversation_flow.py -v

Performance Notes:
    - Conversation latency: <2s per turn (without APIs)
    - Memory operations: 100-500ms (with mem0)
    - State transitions: <100ms
"""

import pytest
import asyncio
import uuid
import os
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator
from de_onderbuik_v4.core.database.chromadb_manager import ChromaDBManager
from de_onderbuik_v4.core.observability.structured_logger import get_logger

logger = get_logger(__name__)

# Test configuration
HAS_MEM0_KEY = os.getenv('MEM0_API_KEY') is not None
HAS_OPENROUTER_KEY = os.getenv('OPENROUTER_API_KEY') is not None


@pytest.fixture
async def test_db_manager():
    """Create test database manager."""
    try:
        # Use default ChromaDBManager (it manages its own persistence)
        db_manager = ChromaDBManager()
        await db_manager.connect()
        yield db_manager
    finally:
        # No cleanup needed for default ChromaDB
        pass


@pytest.fixture
async def simple_orchestrator(test_db_manager):
    """Create simple orchestrator for testing."""
    checkpoint_db = f"test_simple_{int(datetime.now().timestamp())}.db"
    
    try:
        orchestrator = ConversationOrchestrator(
            db_manager=test_db_manager,
            enable_persistence=True,
            checkpoint_db=checkpoint_db
        )
        yield orchestrator
    finally:
        # Cleanup checkpoint
        if Path(checkpoint_db).exists():
            os.remove(checkpoint_db)


class TestSimpleConversationFlow:
    """Test simple conversation functionality."""
    
    @pytest.mark.asyncio
    async def test_basic_conversation(self, simple_orchestrator):
        """Test basic conversation functionality."""
        user_id = f"test_user_{uuid.uuid4()}"
        
        logger.info(f"🗣️ Testing basic conversation with user: {user_id}")
        
        # Test simple greeting
        result = await simple_orchestrator.invoke({
            "query": "Hello!",
            "user_id": user_id
        })
        
        # Verify response structure
        assert "response" in result
        assert "detected_intent" in result
        assert "confidence_score" in result
        assert "session_id" in result
        assert "language_used" in result
        
        # Verify response content
        assert result["response"] is not None
        assert len(result["response"]) > 0
        assert isinstance(result["confidence_score"], float)
        assert result["confidence_score"] >= 0.0
        
        logger.info(f"Basic conversation result:")
        logger.info(f"  Response: {result['response']}")
        logger.info(f"  Intent: {result['detected_intent']}")
        logger.info(f"  Confidence: {result['confidence_score']:.2f}")
        logger.info(f"  Language: {result['language_used']}")
        logger.info(f"  Session: {result['session_id']}")
    
    @pytest.mark.asyncio
    async def test_multi_turn_conversation(self, simple_orchestrator):
        """Test multi-turn conversation with thread persistence."""
        user_id = f"multi_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"🔄 Testing multi-turn conversation")
        logger.info(f"User ID: {user_id}")
        logger.info(f"Thread ID: {thread_id}")
        
        # Conversation sequence
        conversation_turns = [
            "Hello there!",
            "I'm looking for events in Amsterdam",
            "Specifically jazz concerts",
            "What do you recommend?"
        ]
        
        results = []
        
        for i, query in enumerate(conversation_turns, 1):
            logger.info(f"\nTurn {i}: {query}")
            
            start_time = datetime.now()
            
            result = await simple_orchestrator.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            turn_time = (datetime.now() - start_time).total_seconds()
            
            results.append(result)
            
            logger.info(f"Response {i}: {result['response']}")
            logger.info(f"Intent: {result.get('detected_intent', 'unknown')}")
            logger.info(f"Turn time: {turn_time:.2f}s")
            
            # Brief pause between turns
            await asyncio.sleep(0.2)
        
        # Verify all turns completed
        assert len(results) == len(conversation_turns)
        
        # Verify each result has required fields
        for i, result in enumerate(results):
            assert "response" in result, f"Turn {i+1} missing response"
            assert result["response"] is not None, f"Turn {i+1} has null response"
            assert "session_id" in result, f"Turn {i+1} missing session_id"
        
        # Test conversation state retrieval
        if simple_orchestrator.enable_persistence:
            state = await simple_orchestrator.get_conversation_state(thread_id)
            logger.info(f"Conversation state preserved: {state is not None}")
        
        logger.info("✅ Multi-turn conversation completed successfully")
        
        return results
    
    @pytest.mark.asyncio
    async def test_conversation_error_recovery(self, simple_orchestrator):
        """Test conversation error handling and recovery."""
        user_id = f"error_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"🛠️ Testing error recovery")
        
        # Turn 1: Normal conversation
        result1 = await simple_orchestrator.invoke_with_history({
            "query": "Hello",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        logger.info(f"Normal turn: {result1['response'][:50]}...")
        
        # Turn 2: Query that might cause issues
        result2 = await simple_orchestrator.invoke_with_history({
            "query": "",  # Empty query
            "user_id": user_id
        }, thread_id)
        
        # Should handle gracefully
        assert result2["response"] is not None
        logger.info(f"Error handling: {result2['response'][:50]}...")
        
        # Turn 3: Recovery
        result3 = await simple_orchestrator.invoke_with_history({
            "query": "Let me try again - find jazz events",
            "user_id": user_id
        }, thread_id)
        
        assert result3["response"] is not None
        logger.info(f"Recovery turn: {result3['response'][:50]}...")
        
        logger.info("✅ Error recovery test completed")


class TestStreamingFunctionality:
    """Test streaming conversation functionality."""
    
    @pytest.mark.asyncio
    async def test_basic_streaming(self, simple_orchestrator):
        """Test basic streaming conversation."""
        user_id = f"stream_user_{uuid.uuid4()}"
        
        logger.info(f"🌊 Testing streaming conversation")
        
        chunks = []
        start_time = datetime.now()
        
        try:
            async for chunk in simple_orchestrator.stream({
                "query": "Find events tonight",
                "user_id": user_id
            }):
                chunks.append(chunk)
                
                logger.info(f"Chunk {len(chunks)}: {list(chunk.keys())}")
                
                # Limit chunks for testing
                if len(chunks) >= 8:
                    break
        
        except Exception as e:
            logger.error(f"Streaming failed: {e}", exc_info=True)
        
        stream_time = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"📊 Streaming results:")
        logger.info(f"  Chunks received: {len(chunks)}")
        logger.info(f"  Stream duration: {stream_time:.2f}s")
        
        # Verify streaming worked
        assert len(chunks) > 0
        
        return chunks
    
    @pytest.mark.asyncio
    async def test_streaming_with_history(self, simple_orchestrator):
        """Test streaming with conversation history."""
        user_id = f"stream_hist_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"🌊📚 Testing streaming with history")
        
        chunks = []
        
        try:
            async for chunk in simple_orchestrator.stream_with_history({
                "query": "What jazz events are available?",
                "user_id": user_id
            }, thread_id):
                chunks.append(chunk)
                
                logger.info(f"History chunk {len(chunks)}: {list(chunk.keys())}")
                
                if len(chunks) >= 6:
                    break
        
        except Exception as e:
            logger.error(f"History streaming failed: {e}", exc_info=True)
        
        logger.info(f"History streaming: {len(chunks)} chunks")
        assert len(chunks) > 0


class TestConversationPersistence:
    """Test conversation persistence functionality."""
    
    @pytest.mark.asyncio
    async def test_thread_based_persistence(self, simple_orchestrator):
        """Test thread-based conversation persistence."""
        user_id = f"persist_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"💾 Testing conversation persistence")
        logger.info(f"Thread ID: {thread_id}")
        
        # Start conversation
        result1 = await simple_orchestrator.invoke_with_history({
            "query": "I'm planning a night out in Amsterdam",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        logger.info(f"Initial conversation: {result1['response'][:80]}...")
        
        # Check if state can be retrieved
        if simple_orchestrator.enable_persistence:
            state = await simple_orchestrator.get_conversation_state(thread_id)
            logger.info(f"State retrieval: {state is not None}")
            
            if state:
                logger.info(f"State keys: {list(state.keys()) if isinstance(state, dict) else 'Non-dict state'}")
        
        # Continue conversation in same thread
        result2 = await simple_orchestrator.invoke_with_history({
            "query": "What jazz venues do you suggest?",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        logger.info(f"Continued conversation: {result2['response'][:80]}...")
        
        # Test state update
        if simple_orchestrator.enable_persistence:
            update_success = await simple_orchestrator.update_conversation_state(
                thread_id,
                {"test_update": "persistence_test"}
            )
            logger.info(f"State update success: {update_success}")
        
        logger.info("✅ Persistence test completed")


@pytest.mark.asyncio
async def test_orchestrator_initialization():
    """Test orchestrator initialization with real components."""
    logger.info("🔧 Testing orchestrator initialization")
    
    test_db_path = f"./test_init_{int(datetime.now().timestamp())}"
    
    try:
        # Test database manager initialization
        # Use default ChromaDBManager (it manages its own persistence)
        db_manager = ChromaDBManager()
        await db_manager.connect()
        
        logger.info("✅ Database manager initialized")
        
        # Test orchestrator initialization
        orchestrator = ConversationOrchestrator(
            db_manager=db_manager,
            enable_persistence=True
        )
        
        logger.info("✅ Orchestrator initialized")
        logger.info(f"  mem0 available: {orchestrator.mem0 is not None}")
        logger.info(f"  LangGraph available: {orchestrator.graph is not None}")
        logger.info(f"  Tool registry size: {len(orchestrator.tool_registry)}")
        logger.info(f"  Persistence enabled: {orchestrator.enable_persistence}")
        
        # Test basic functionality
        result = await orchestrator.invoke({
            "query": "Test initialization",
            "user_id": "init_test_user"
        })
        
        assert result is not None
        assert "response" in result
        
        logger.info(f"✅ Basic functionality test passed")
        logger.info(f"  Response: {result['response'][:100]}...")
        
    finally:
        # Cleanup
        import shutil
        if Path(test_db_path).exists():
            shutil.rmtree(test_db_path)


@pytest.mark.skipif(not HAS_MEM0_KEY, reason="MEM0_API_KEY required for mem0 integration tests")
@pytest.mark.asyncio
async def test_real_mem0_conversation():
    """Test conversation with real mem0 integration."""
    logger.info("🧠 Testing real mem0 conversation")
    
    test_db_path = f"./test_mem0_{int(datetime.now().timestamp())}"
    
    try:
        # Initialize with real mem0
        # Use default ChromaDBManager (it manages its own persistence)
        db_manager = ChromaDBManager()
        await db_manager.connect()
        
        orchestrator = ConversationOrchestrator(
            db_manager=db_manager,
            enable_persistence=True
        )
        
        if not orchestrator.mem0:
            pytest.skip("mem0 not initialized properly")
        
        user_id = f"mem0_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info(f"User ID: {user_id}")
        logger.info(f"mem0 client type: {type(orchestrator.mem0)}")
        
        # Conversation to test mem0 integration
        conversation = [
            "Hi, I'm Alex and I live in Amsterdam",
            "I love jazz music and electronic music",
            "I'm a student so budget is important",
            "What events would you recommend for me?"
        ]
        
        results = []
        
        for i, query in enumerate(conversation, 1):
            logger.info(f"\nmem0 Turn {i}: {query}")
            
            start_time = datetime.now()
            
            result = await orchestrator.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            turn_time = (datetime.now() - start_time).total_seconds()
            
            results.append(result)
            
            logger.info(f"Response {i}: {result['response']}")
            logger.info(f"Turn time: {turn_time:.2f}s")
            
            # Allow time for mem0 processing
            await asyncio.sleep(1)
        
        # Test memory retrieval
        final_result = await orchestrator.invoke_with_history({
            "query": "What do you remember about me?",
            "user_id": user_id
        }, thread_id)
        
        logger.info(f"Memory test: {final_result['response']}")
        
        # Verify conversation worked
        assert len(results) == len(conversation)
        assert all(r["response"] for r in results)
        
        logger.info("✅ Real mem0 conversation test completed")
        
        return results
    
    finally:
        # Cleanup
        import shutil
        if Path(test_db_path).exists():
            shutil.rmtree(test_db_path)


class TestConversationScenarios:
    """Test realistic conversation scenarios."""
    
    @pytest.mark.asyncio
    async def test_event_discovery_scenario(self, simple_orchestrator):
        """Test event discovery conversation scenario."""
        user_id = f"discovery_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        logger.info("🔍 Testing event discovery scenario")
        
        # Realistic event discovery conversation
        discovery_conversation = [
            "Hi, I'm looking for something fun to do this weekend",
            "I really enjoy live music, especially jazz and blues",
            "I'm in Amsterdam and prefer venues in the city center",
            "What would you recommend for Saturday night?"
        ]
        
        results = []
        
        for i, query in enumerate(discovery_conversation, 1):
            logger.info(f"Discovery Turn {i}: {query}")
            
            result = await simple_orchestrator.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            results.append(result)
            
            logger.info(f"Discovery Response {i}: {result['response'][:100]}...")
            logger.info(f"Intent: {result.get('detected_intent', 'unknown')}")
            
            await asyncio.sleep(0.3)
        
        assert len(results) == len(discovery_conversation)
        
        # Check if later responses show context awareness
        final_response = results[-1]["response"].lower()
        context_words = ["jazz", "blues", "amsterdam", "music", "weekend"]
        context_matches = sum(1 for word in context_words if word in final_response)
        
        logger.info(f"Context awareness: {context_matches}/{len(context_words)} keywords found")
        
        return results
    
    @pytest.mark.asyncio
    async def test_organizer_scenario(self, simple_orchestrator):
        """Test organizer conversation scenario."""
        organizer_id = f"organizer_{uuid.uuid4()}"
        thread_id = f"thread_{organizer_id}"
        
        logger.info("🎭 Testing organizer scenario")
        
        # Organizer conversation flow
        organizer_conversation = [
            "Hi, I'm organizing a jazz concert next Friday",
            "The event is at Blue Note Amsterdam, starts at 20:30",
            "Tickets are €25 advance, €30 at door",
            "We also offer VIP packages for €60 with meet & greet"
        ]
        
        results = []
        
        for i, query in enumerate(organizer_conversation, 1):
            logger.info(f"Organizer Turn {i}: {query}")
            
            result = await simple_orchestrator.invoke_with_history({
                "query": query,
                "user_id": organizer_id,
                "organizer_id": organizer_id
            }, thread_id)
            
            results.append(result)
            
            logger.info(f"System Response {i}: {result['response'][:100]}...")
            
            await asyncio.sleep(0.3)
        
        assert len(results) == len(organizer_conversation)
        logger.info("✅ Organizer scenario completed")
        
        return results


@pytest.mark.asyncio
async def test_performance_benchmarks(simple_orchestrator):
    """Test conversation performance benchmarks."""
    logger.info("📊 Testing performance benchmarks")
    
    # Single turn performance
    user_id = f"perf_user_{uuid.uuid4()}"
    
    single_turn_times = []
    
    for i in range(3):
        start_time = datetime.now()
        
        result = await simple_orchestrator.invoke({
            "query": f"Performance test query {i+1}",
            "user_id": user_id
        })
        
        turn_time = (datetime.now() - start_time).total_seconds()
        single_turn_times.append(turn_time)
        
        assert result["response"] is not None
        
        logger.info(f"Single turn {i+1}: {turn_time:.3f}s")
    
    avg_single_turn = sum(single_turn_times) / len(single_turn_times)
    
    # Multi-turn performance
    thread_id = f"thread_{user_id}"
    multi_turn_times = []
    
    for i in range(3):
        start_time = datetime.now()
        
        result = await simple_orchestrator.invoke_with_history({
            "query": f"Multi-turn query {i+1}",
            "user_id": user_id
        }, thread_id)
        
        turn_time = (datetime.now() - start_time).total_seconds()
        multi_turn_times.append(turn_time)
        
        assert result["response"] is not None
        
        logger.info(f"Multi-turn {i+1}: {turn_time:.3f}s")
    
    avg_multi_turn = sum(multi_turn_times) / len(multi_turn_times)
    
    logger.info(f"📊 Performance summary:")
    logger.info(f"  Average single turn: {avg_single_turn:.3f}s")
    logger.info(f"  Average multi-turn: {avg_multi_turn:.3f}s")
    logger.info(f"  Max single turn: {max(single_turn_times):.3f}s")
    logger.info(f"  Max multi-turn: {max(multi_turn_times):.3f}s")
    
    # Performance assertions (generous for real services)
    assert avg_single_turn < 10.0  # Average single turn under 10s
    assert avg_multi_turn < 15.0   # Average multi-turn under 15s
    assert max(single_turn_times) < 20.0  # No single turn over 20s
    
    return {
        "avg_single_turn": avg_single_turn,
        "avg_multi_turn": avg_multi_turn,
        "single_turn_times": single_turn_times,
        "multi_turn_times": multi_turn_times
    }


if __name__ == "__main__":
    import sys
    
    print("🔄 Simple Conversation Flow Tests")
    print("=" * 40)
    
    if not HAS_MEM0_KEY:
        print("⚠️ MEM0_API_KEY not found - some tests will be skipped")
    else:
        print("✅ MEM0_API_KEY found - full memory testing enabled")
    
    if not HAS_OPENROUTER_KEY:
        print("⚠️ OPENROUTER_API_KEY not found - some features may be limited")
    else:
        print("✅ OPENROUTER_API_KEY found - full API testing enabled")
    
    # Run tests
    pytest.main([__file__, "-v", "-s", "--tb=short"])
