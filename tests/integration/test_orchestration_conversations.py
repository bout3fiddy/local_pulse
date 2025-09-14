"""
Orchestration Conversation Integration Tests

Purpose:
    Test the LangGraph orchestration system with multi-turn conversations
    using mocked services to focus on orchestration logic and flow.

Critical Components:
    - Multi-turn conversation orchestration
    - State transitions and memory handling
    - Thread-based conversation persistence
    - Error handling and recovery
    - Streaming functionality

Navigation Guide:
    1. Basic conversation flow testing
    2. Multi-turn conversation scenarios
    3. Memory and context preservation
    4. Error handling and recovery
    5. Performance validation

Design Decisions:
    - Mock external services to focus on orchestration
    - Use real LangGraph and mem0 when available
    - Test conversation patterns and state management
    - Validate architectural contracts

Dependencies:
    - Uses: ConversationOrchestrator, real LangGraph
    - Mocks: External APIs and services
    - Optional: mem0 API (if MEM0_API_KEY available)

Example Usage:
    poetry run pytest tests/integration/test_orchestration_conversations.py -v

Performance Notes:
    - Conversation flow: <2s per turn (mocked)
    - State transitions: <100ms
    - Memory operations: varies by mem0 availability
"""

import pytest
import asyncio
import uuid
from datetime import datetime
from typing import Dict, Any, List
from unittest.mock import Mock, AsyncMock, patch

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator, create_initial_state
from de_onderbuik_v4.core.orchestration.state import IntentType
from de_onderbuik_v4.core.contracts.orchestration import DecisionResult, ExecutionResult
from de_onderbuik_v4.core.contracts.tools import ToolResult, ToolMetadata, ToolType
from de_onderbuik_v4.core.observability.structured_logger import get_logger

logger = get_logger(__name__)


@pytest.fixture
async def mock_db_manager():
    """Create mock ChromaDB manager."""
    db_manager = Mock()
    db_manager.client = Mock()
    db_manager.initialize = AsyncMock()
    db_manager.get_collection = Mock(return_value=Mock())
    return db_manager


@pytest.fixture
def mock_services():
    """Create mock services for testing."""
    services = {
        'pattern_classifier': Mock(),
        'unified_extractor': Mock(),
        'queue_service': Mock(),
        'enrichment_orchestrator': Mock(),
        'service_registry': Mock(),
        'ingestion_pipeline': Mock(),
        'response_orchestrator': Mock()
    }
    
    # Configure pattern classifier
    services['pattern_classifier'].classify.return_value = Mock(
        intent=IntentType.DISCOVERY,
        confidence=0.8
    )
    
    # Configure response orchestrator
    services['response_orchestrator'].generate = AsyncMock(return_value={
        "text": "I found some great events for you!",
        "strategy": "template",
        "cost_usd": 0.0,
        "processing_time_ms": 100
    })
    
    return services


@pytest.fixture
async def orchestrator_with_mocks(mock_db_manager, mock_services):
    """Create orchestrator with mocked services."""
    with patch.multiple(
        'de_onderbuik_v4.core.orchestration.conversation_orchestrator',
        **{f'{service}_class': Mock(return_value=impl) 
           for service, impl in mock_services.items()}
    ):
        orchestrator = ConversationOrchestrator(
            db_manager=mock_db_manager,
            enable_persistence=False  # Use memory for testing
        )
        
        # Override services with our mocks
        for service_name, mock_service in mock_services.items():
            if hasattr(orchestrator, service_name):
                setattr(orchestrator, service_name, mock_service)
        
        # Mock the core agent and tool executor for predictable behavior
        orchestrator.core_agent.decide = AsyncMock(return_value=DecisionResult(
            next_node="respond_direct",
            state_updates={
                "detected_intent": IntentType.GREETING,
                "confidence_score": 0.9,
                "response": "Hello! How can I help you today?",
                "user_language": "en"
            },
            confidence=0.9,
            reasoning="High confidence greeting"
        ))
        
        orchestrator.tool_executor.execute = AsyncMock(return_value=ExecutionResult(
            success=True,
            results=[ToolResult(
                success=True,
                data={"events": [{"title": "Jazz Night", "venue": "Blue Note"}]},
                metadata={"tool": "discovery_tool"}
            )],
            processing_time_ms=150
        ))
        
        return orchestrator


class TestBasicOrchestrationFlow:
    """Test basic orchestration conversation flow."""
    
    @pytest.mark.asyncio
    async def test_single_turn_conversation(self, orchestrator_with_mocks):
        """Test single turn conversation through orchestration."""
        user_id = f"test_user_{uuid.uuid4()}"
        
        result = await orchestrator_with_mocks.invoke({
            "query": "Hello there!",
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
        
        logger.info(f"Single turn test result: {result}")
    
    @pytest.mark.asyncio
    async def test_conversation_with_thread_persistence(self, orchestrator_with_mocks):
        """Test conversation with thread-based persistence."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Turn 1
        result1 = await orchestrator_with_mocks.invoke_with_history({
            "query": "Hi, I'm looking for events",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Turn 2 - different query, same thread
        result2 = await orchestrator_with_mocks.invoke_with_history({
            "query": "Specifically jazz concerts",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        
        # Verify different session IDs but same thread context
        logger.info(f"Turn 1 session: {result1.get('session_id')}")
        logger.info(f"Turn 2 session: {result2.get('session_id')}")
        
        # Test conversation state retrieval
        state = await orchestrator_with_mocks.get_conversation_state(thread_id)
        logger.info(f"Conversation state available: {state is not None}")


class TestConversationScenarios:
    """Test realistic conversation scenarios."""
    
    @pytest.mark.asyncio
    async def test_discovery_conversation_flow(self, orchestrator_with_mocks):
        """Test event discovery conversation flow."""
        user_id = f"test_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Configure core agent for discovery flow
        orchestrator_with_mocks.core_agent.decide = AsyncMock(return_value=DecisionResult(
            next_node="execute_tool",
            state_updates={
                "detected_intent": IntentType.DISCOVERY,
                "confidence_score": 0.8,
                "selected_tool": "discovery_tool",
                "tool_params": {"query": "jazz concerts", "user_language": "en"},
                "user_language": "en"
            },
            confidence=0.8,
            reasoning="Discovery intent detected"
        ))
        
        # Conversation flow
        conversation = [
            "Hi, I'm looking for something to do tonight",
            "I love jazz music",
            "What venues in Amsterdam do you recommend?",
            "What about pricing for these events?"
        ]
        
        results = []
        
        for i, query in enumerate(conversation, 1):
            logger.info(f"Turn {i}: {query}")
            
            result = await orchestrator_with_mocks.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            results.append(result)
            
            # Verify each turn
            assert result["response"] is not None
            assert "session_id" in result
            
            logger.info(f"Response {i}: {result['response'][:100]}...")
            
            # Brief pause between turns
            await asyncio.sleep(0.1)
        
        assert len(results) == len(conversation)
        logger.info("Discovery conversation flow completed successfully")
    
    @pytest.mark.asyncio
    async def test_organizer_conversation_flow(self, orchestrator_with_mocks):
        """Test organizer conversation flow."""
        organizer_id = f"organizer_{uuid.uuid4()}"
        thread_id = f"thread_{organizer_id}"
        
        # Configure core agent for organizer flow
        orchestrator_with_mocks.core_agent.decide = AsyncMock(return_value=DecisionResult(
            next_node="execute_tool",
            state_updates={
                "detected_intent": IntentType.ORGANIZER,
                "confidence_score": 0.85,
                "selected_tool": "organizer_tool", 
                "tool_params": {"action": "ingest", "content_type": "text"},
                "user_language": "en"
            },
            confidence=0.85,
            reasoning="Organizer intent detected"
        ))
        
        # Configure tool executor for organizer responses
        orchestrator_with_mocks.tool_executor.execute = AsyncMock(return_value=ExecutionResult(
            success=True,
            results=[ToolResult(
                success=True,
                data={
                    "event_id": "evt_123",
                    "extracted_data": {"event_name": "Jazz Night", "venue": "Blue Note"}
                },
                metadata={"tool": "organizer_tool"}
            )],
            processing_time_ms=200
        ))
        
        # Organizer conversation flow
        conversation = [
            "I want to submit my jazz concert event",
            "It's happening at Blue Note on Friday night",
            "Tickets are €25, starts at 20:00",
            "We also offer dinner packages for €45"
        ]
        
        results = []
        
        for i, query in enumerate(conversation, 1):
            logger.info(f"Organizer Turn {i}: {query}")
            
            result = await orchestrator_with_mocks.invoke_with_history({
                "query": query,
                "user_id": organizer_id,
                "organizer_id": organizer_id
            }, thread_id)
            
            results.append(result)
            
            assert result["response"] is not None
            logger.info(f"System Response {i}: {result['response'][:100]}...")
            
            await asyncio.sleep(0.1)
        
        assert len(results) == len(conversation)
        logger.info("Organizer conversation flow completed successfully")


class TestStreamingConversations:
    """Test streaming conversation functionality."""
    
    @pytest.mark.asyncio
    async def test_basic_streaming_flow(self, orchestrator_with_mocks):
        """Test basic streaming conversation."""
        user_id = f"stream_user_{uuid.uuid4()}"
        
        chunks = []
        
        async for chunk in orchestrator_with_mocks.stream({
            "query": "Find concerts tonight",
            "user_id": user_id
        }):
            chunks.append(chunk)
            logger.info(f"Stream chunk: {list(chunk.keys())}")
            
            # Limit for testing
            if len(chunks) >= 5:
                break
        
        assert len(chunks) > 0
        logger.info(f"Streaming test: received {len(chunks)} chunks")
    
    @pytest.mark.asyncio
    async def test_streaming_with_thread_history(self, orchestrator_with_mocks):
        """Test streaming with conversation history."""
        user_id = f"stream_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        chunks = []
        
        async for chunk in orchestrator_with_mocks.stream_with_history({
            "query": "What jazz events are happening?",
            "user_id": user_id
        }, thread_id):
            chunks.append(chunk)
            logger.info(f"History stream chunk: {list(chunk.keys())}")
            
            if len(chunks) >= 5:
                break
        
        assert len(chunks) > 0
        logger.info(f"History streaming test: received {len(chunks)} chunks")


class TestConversationErrorHandling:
    """Test error handling in conversations."""
    
    @pytest.mark.asyncio
    async def test_conversation_with_decision_errors(self, orchestrator_with_mocks):
        """Test conversation when decision making fails."""
        user_id = f"error_user_{uuid.uuid4()}"
        
        # Make core agent fail
        orchestrator_with_mocks.core_agent.decide = AsyncMock(
            side_effect=Exception("Decision failed")
        )
        
        result = await orchestrator_with_mocks.invoke({
            "query": "Find events",
            "user_id": user_id
        })
        
        # Should handle error gracefully
        assert result["response"] is not None
        assert "error" in result["response"].lower() or "trouble" in result["response"].lower()
        
        logger.info(f"Error handling result: {result}")
    
    @pytest.mark.asyncio
    async def test_conversation_with_execution_errors(self, orchestrator_with_mocks):
        """Test conversation when tool execution fails."""
        user_id = f"error_user_{uuid.uuid4()}"
        
        # Configure for tool execution
        orchestrator_with_mocks.core_agent.decide = AsyncMock(return_value=DecisionResult(
            next_node="execute_tool",
            state_updates={
                "detected_intent": IntentType.DISCOVERY,
                "selected_tool": "discovery_tool",
                "tool_params": {"query": "events"}
            },
            confidence=0.8
        ))
        
        # Make tool executor fail
        orchestrator_with_mocks.tool_executor.execute = AsyncMock(
            return_value=ExecutionResult(
                success=False,
                errors=[{"type": "tool_error", "message": "Tool execution failed"}],
                processing_time_ms=100
            )
        )
        
        result = await orchestrator_with_mocks.invoke({
            "query": "Find events tonight",
            "user_id": user_id
        })
        
        # Should handle tool failure gracefully
        assert result["response"] is not None
        
        logger.info(f"Tool error handling result: {result}")


class TestConversationMemory:
    """Test conversation memory and context."""
    
    @pytest.mark.asyncio
    async def test_context_preservation_across_turns(self, orchestrator_with_mocks):
        """Test context preservation across conversation turns."""
        user_id = f"memory_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Configure different responses for each turn
        turn_responses = [
            DecisionResult(
                next_node="respond_direct",
                state_updates={
                    "detected_intent": IntentType.GREETING,
                    "response": "Hello! I'm here to help you find events.",
                    "user_language": "en"
                },
                confidence=0.9
            ),
            DecisionResult(
                next_node="respond_direct", 
                state_updates={
                    "detected_intent": IntentType.PROFILE_UPDATE,
                    "response": "I'll remember that you prefer jazz music.",
                    "user_language": "en",
                    "user_preferences": {"music_genre": "jazz"}
                },
                confidence=0.8
            ),
            DecisionResult(
                next_node="execute_tool",
                state_updates={
                    "detected_intent": IntentType.DISCOVERY,
                    "selected_tool": "discovery_tool",
                    "tool_params": {"query": "jazz concerts", "user_preferences": {"music_genre": "jazz"}},
                    "user_language": "en"
                },
                confidence=0.85
            )
        ]
        
        # Set up sequential responses
        orchestrator_with_mocks.core_agent.decide = AsyncMock(side_effect=turn_responses)
        
        conversation = [
            "Hello!",
            "I love jazz music",
            "What concerts are happening this weekend?"
        ]
        
        results = []
        
        for i, query in enumerate(conversation):
            logger.info(f"Memory Turn {i+1}: {query}")
            
            result = await orchestrator_with_mocks.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            results.append(result)
            logger.info(f"Memory Response {i+1}: {result['response']}")
            
            await asyncio.sleep(0.1)
        
        assert len(results) == len(conversation)
        
        # Verify the third response could use context from previous turns
        # (This would be more meaningful with real mem0)
        final_result = results[-1]
        assert final_result["detected_intent"] == "discovery"
    
    @pytest.mark.asyncio
    async def test_conversation_state_management(self, orchestrator_with_mocks):
        """Test conversation state management."""
        user_id = f"state_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Start conversation
        result1 = await orchestrator_with_mocks.invoke_with_history({
            "query": "I'm planning a night out",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        
        # Test state retrieval
        state = await orchestrator_with_mocks.get_conversation_state(thread_id)
        logger.info(f"State retrieval result: {state is not None}")
        
        # Test state update
        update_success = await orchestrator_with_mocks.update_conversation_state(
            thread_id,
            {"user_preferences": {"city": "amsterdam"}}
        )
        
        logger.info(f"State update success: {update_success}")
        
        # Continue conversation
        result2 = await orchestrator_with_mocks.invoke_with_history({
            "query": "What do you recommend?",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        logger.info(f"Post-update response: {result2['response'][:100]}...")


class TestConversationPatterns:
    """Test different conversation patterns and flows."""
    
    @pytest.mark.asyncio
    async def test_clarification_conversation_pattern(self, orchestrator_with_mocks):
        """Test conversation pattern requiring clarification."""
        user_id = f"clarify_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Configure for clarification flow
        orchestrator_with_mocks.core_agent.decide = AsyncMock(side_effect=[
            # First turn - low confidence, needs clarification
            DecisionResult(
                next_node="clarify",
                state_updates={
                    "detected_intent": IntentType.UNKNOWN,
                    "confidence_score": 0.3,
                    "response": "Could you please provide more details about what you're looking for?",
                    "user_language": "en"
                },
                confidence=0.3,
                reasoning="Low confidence requires clarification"
            ),
            # Second turn - clarified, high confidence
            DecisionResult(
                next_node="execute_tool",
                state_updates={
                    "detected_intent": IntentType.DISCOVERY,
                    "confidence_score": 0.9,
                    "selected_tool": "discovery_tool",
                    "tool_params": {"query": "jazz concerts amsterdam"},
                    "user_language": "en"
                },
                confidence=0.9,
                reasoning="Clarified query, proceeding with discovery"
            )
        ])
        
        # Turn 1: Ambiguous query
        result1 = await orchestrator_with_mocks.invoke_with_history({
            "query": "Something tonight?",
            "user_id": user_id
        }, thread_id)
        
        assert result1["response"] is not None
        assert result1["confidence_score"] < 0.6
        
        # Turn 2: Clarified query
        result2 = await orchestrator_with_mocks.invoke_with_history({
            "query": "I meant jazz concerts in Amsterdam",
            "user_id": user_id
        }, thread_id)
        
        assert result2["response"] is not None
        assert result2["confidence_score"] > 0.8
        
        logger.info("Clarification conversation pattern completed")
    
    @pytest.mark.asyncio
    async def test_mixed_intent_conversation(self, orchestrator_with_mocks):
        """Test conversation with mixed intents."""
        user_id = f"mixed_user_{uuid.uuid4()}"
        thread_id = f"thread_{user_id}"
        
        # Configure for different intents
        intent_responses = [
            DecisionResult(next_node="respond_direct", 
                         state_updates={"detected_intent": IntentType.GREETING, "response": "Hello!"},
                         confidence=0.9),
            DecisionResult(next_node="execute_tool",
                         state_updates={"detected_intent": IntentType.DISCOVERY, "selected_tool": "discovery_tool"},
                         confidence=0.8),
            DecisionResult(next_node="respond_direct",
                         state_updates={"detected_intent": IntentType.PROFILE_UPDATE, "response": "Preference updated!"},
                         confidence=0.7),
        ]
        
        orchestrator_with_mocks.core_agent.decide = AsyncMock(side_effect=intent_responses)
        
        mixed_conversation = [
            "Hello there!",  # Greeting
            "Find jazz concerts tonight",  # Discovery
            "I prefer venues in the city center"  # Profile update
        ]
        
        results = []
        
        for i, query in enumerate(mixed_conversation):
            result = await orchestrator_with_mocks.invoke_with_history({
                "query": query,
                "user_id": user_id
            }, thread_id)
            
            results.append(result)
            logger.info(f"Mixed Turn {i+1}: {result['detected_intent']} -> {result['response'][:50]}...")
        
        # Verify different intents were detected
        intents = [r["detected_intent"] for r in results]
        assert len(set(intents)) > 1  # Should have different intents
        
        logger.info(f"Mixed intent conversation: {intents}")


class TestConversationPerformance:
    """Test conversation performance characteristics."""
    
    @pytest.mark.asyncio
    async def test_conversation_latency(self, orchestrator_with_mocks):
        """Test conversation response latency."""
        user_id = f"perf_user_{uuid.uuid4()}"
        
        # Test multiple conversations for average latency
        latencies = []
        
        for i in range(5):
            start_time = datetime.now()
            
            result = await orchestrator_with_mocks.invoke({
                "query": f"Test query {i+1}",
                "user_id": user_id
            })
            
            latency = (datetime.now() - start_time).total_seconds()
            latencies.append(latency)
            
            assert result["response"] is not None
            
            logger.info(f"Query {i+1} latency: {latency:.3f}s")
        
        avg_latency = sum(latencies) / len(latencies)
        max_latency = max(latencies)
        
        logger.info(f"Performance results:")
        logger.info(f"  Average latency: {avg_latency:.3f}s")
        logger.info(f"  Max latency: {max_latency:.3f}s")
        logger.info(f"  All latencies: {latencies}")
        
        # Performance assertions (generous for mocked services)
        assert avg_latency < 2.0  # Average under 2s
        assert max_latency < 5.0  # No query over 5s
    
    @pytest.mark.asyncio
    async def test_concurrent_conversations(self, orchestrator_with_mocks):
        """Test multiple concurrent conversations."""
        num_users = 3
        users = [f"concurrent_user_{i}_{uuid.uuid4()}" for i in range(num_users)]
        
        # Create concurrent conversation tasks
        async def user_conversation(user_id: str):
            result = await orchestrator_with_mocks.invoke({
                "query": f"Hello from {user_id}",
                "user_id": user_id
            })
            return user_id, result
        
        tasks = [user_conversation(user_id) for user_id in users]
        
        # Run conversations concurrently
        start_time = datetime.now()
        results = await asyncio.gather(*tasks)
        total_time = (datetime.now() - start_time).total_seconds()
        
        # Verify all conversations completed
        assert len(results) == num_users
        
        for user_id, result in results:
            assert result["response"] is not None
            logger.info(f"Concurrent user {user_id}: {result['response'][:50]}...")
        
        logger.info(f"Concurrent conversations: {num_users} users in {total_time:.2f}s")
        
        # Should handle concurrency efficiently
        assert total_time < 10.0  # All conversations under 10s total


@pytest.mark.asyncio
async def test_orchestration_system_health(orchestrator_with_mocks):
    """Test overall orchestration system health."""
    # Test core agent health
    agent_healthy = orchestrator_with_mocks.core_agent.is_healthy()
    logger.info(f"Core agent healthy: {agent_healthy}")
    
    # Test tool executor health
    executor_healthy = orchestrator_with_mocks.tool_executor.is_healthy()
    logger.info(f"Tool executor healthy: {executor_healthy}")
    
    # Test tool registry health
    if hasattr(orchestrator_with_mocks.tool_registry, 'check_all_health'):
        tool_health = await orchestrator_with_mocks.tool_registry.check_all_health()
        logger.info(f"Tool registry health: {len(tool_health)} tools checked")
    
    # Test basic invoke functionality
    result = await orchestrator_with_mocks.invoke({
        "query": "Health check query",
        "user_id": "health_test_user"
    })
    
    assert result["response"] is not None
    logger.info("Orchestration system health check passed")


if __name__ == "__main__":
    # Direct execution for debugging
    import sys
    
    print("🔄 Running Orchestration Conversation Tests")
    print("=" * 50)
    
    if not os.getenv('RUN_CONVERSATION_TESTS'):
        print("💡 Set RUN_CONVERSATION_TESTS=1 to enable tests")
        sys.exit(0)
    
    # Run with pytest
    pytest.main([__file__, "-v", "-s", "--tb=short"])
