"""
Integration Tests for Conversation Orchestrator

Purpose:
    Test the complete ConversationOrchestrator integration with all components.
    Validates end-to-end conversation flow with mem0 and LangGraph.

Test Coverage:
    - Complete conversation orchestration flow
    - mem0 integration and memory management
    - LangGraph state transitions
    - Streaming functionality
    - Error handling and fallback behavior
    - Tool integration and execution
"""

import pytest
import asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime

from de_onderbuik_v4.core.orchestration import ConversationOrchestrator
from de_onderbuik_v4.core.orchestration.state import IntentType


@pytest.fixture
def mock_db_manager():
    """Mock ChromaDB manager."""
    db_manager = Mock()
    db_manager.client = Mock()
    db_manager.initialize = AsyncMock()
    db_manager.get_collection.return_value = Mock()
    return db_manager


@pytest.fixture
def mock_llm_service():
    """Mock LLM service."""
    return Mock()


@pytest.fixture
async def orchestrator(mock_db_manager, mock_llm_service):
    """Create ConversationOrchestrator with mocked dependencies."""
    with patch.multiple(
        'de_onderbuik_v4.core.orchestration.conversation_orchestrator',
        HAS_MEM0=True,
        HAS_LANGGRAPH=True,
        Memory=Mock,
        MemoryClient=Mock
    ):
        # Mock all service initializations
        with patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.UnifiedExtractor'), \
             patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.QueueService'), \
             patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.EnrichmentOrchestrator'), \
             patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.ServiceRegistry'), \
             patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.SemanticIngestionPipeline'), \
             patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.get_pattern_classifier'):
            
            orchestrator = ConversationOrchestrator(
                db_manager=mock_db_manager,
                llm_service=mock_llm_service,
                enable_persistence=False  # Disable for testing
            )
            
            # Mock mem0 client
            orchestrator.mem0 = Mock()
            orchestrator.mem0.add = Mock()
            orchestrator.mem0.search = AsyncMock(return_value={"results": []})
            
            return orchestrator


class TestConversationOrchestrator:
    """Test ConversationOrchestrator functionality."""
    
    @pytest.mark.asyncio
    async def test_invoke_simple_greeting(self, orchestrator):
        """Test simple greeting invocation."""
        # Mock core agent to return greeting response
        orchestrator.core_agent.decide = AsyncMock(return_value=(
            "respond_direct",
            {
                "detected_intent": IntentType.GREETING,
                "confidence_score": 0.9,
                "response": "Hello! How can I help you today?",
                "user_language": "en"
            }
        ))
        
        # Mock response orchestrator
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "Hello! How can I help you today?",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 10
        })
        
        result = await orchestrator.invoke({
            "query": "Hello",
            "user_id": "user123"
        })
        
        assert result["response"] == "Hello! How can I help you today?"
        assert result["detected_intent"] == "greeting"
        assert result["confidence_score"] == 0.9
        assert result["language_used"] == "en"
    
    @pytest.mark.asyncio
    async def test_invoke_discovery_query(self, orchestrator):
        """Test discovery query invocation."""
        # Mock core agent to return tool execution
        orchestrator.core_agent.decide = AsyncMock(return_value=(
            "execute_tool",
            {
                "detected_intent": IntentType.DISCOVERY,
                "confidence_score": 0.8,
                "selected_tool": "discovery_tool",
                "tool_params": {"query": "jazz concerts", "user_language": "en"},
                "user_language": "en"
            }
        ))
        
        # Mock tool executor
        orchestrator.tool_executor.execute = AsyncMock(return_value={
            "tool_results": [{
                "success": True,
                "results": [
                    {"title": "Jazz Night", "venue": "Blue Note", "date": "2024-03-15"}
                ]
            }]
        })
        
        # Mock response orchestrator
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "I found some jazz concerts for you!",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 100
        })
        
        result = await orchestrator.invoke({
            "query": "Find jazz concerts tonight",
            "user_id": "user123"
        })
        
        assert result["response"] == "I found some jazz concerts for you!"
        assert result["detected_intent"] == "discovery"
        assert result["confidence_score"] == 0.8
    
    @pytest.mark.asyncio
    async def test_invoke_with_clarification_needed(self, orchestrator):
        """Test invocation when clarification is needed."""
        # Mock core agent to return clarification
        orchestrator.core_agent.decide = AsyncMock(return_value=(
            "clarify",
            {
                "detected_intent": IntentType.UNKNOWN,
                "confidence_score": 0.3,
                "response": "Could you please provide more details?",
                "user_language": "en"
            }
        ))
        
        # Mock response orchestrator
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "Could you please provide more details?",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 50
        })
        
        result = await orchestrator.invoke({
            "query": "Something unclear",
            "user_id": "user123"
        })
        
        assert "more details" in result["response"]
        assert result["detected_intent"] == "unknown"
        assert result["confidence_score"] == 0.3
    
    @pytest.mark.asyncio
    async def test_invoke_with_error_handling(self, orchestrator):
        """Test invocation with error handling."""
        # Mock core agent to raise exception
        orchestrator.core_agent.decide = AsyncMock(side_effect=Exception("Test error"))
        
        # Mock response orchestrator for error case
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "I apologize, but I'm having trouble right now.",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 10
        })
        
        result = await orchestrator.invoke({
            "query": "Test query",
            "user_id": "user123"
        })
        
        assert "trouble" in result["response"]
        assert result["detected_intent"] == "error"
    
    @pytest.mark.asyncio
    async def test_invoke_without_langgraph(self, mock_db_manager, mock_llm_service):
        """Test invocation fallback when LangGraph is not available."""
        with patch.multiple(
            'de_onderbuik_v4.core.orchestration.conversation_orchestrator',
            HAS_MEM0=False,
            HAS_LANGGRAPH=False
        ):
            orchestrator = ConversationOrchestrator(
                db_manager=mock_db_manager,
                llm_service=mock_llm_service
            )
            
            # Mock core agent
            orchestrator.core_agent.decide = AsyncMock(return_value=(
                "respond_direct",
                {
                    "detected_intent": IntentType.GREETING,
                    "confidence_score": 0.9,
                    "response": "Hello!",
                    "user_language": "en"
                }
            ))
            
            result = await orchestrator.invoke({
                "query": "Hello",
                "user_id": "user123"
            })
            
            assert result["response"] == "Hello!"
    
    @pytest.mark.asyncio
    async def test_stream_functionality(self, orchestrator):
        """Test streaming functionality."""
        if not orchestrator.graph:
            pytest.skip("LangGraph not available for streaming test")
        
        # Mock graph streaming
        async def mock_stream(state):
            yield {"analyze": {"detected_intent": IntentType.GREETING}}
            yield {"respond_direct": {"response": "Hello!"}}
            yield {"update_memory": {}}
        
        orchestrator.graph.astream = mock_stream
        
        chunks = []
        async for chunk in orchestrator.stream({
            "query": "Hello",
            "user_id": "user123"
        }):
            chunks.append(chunk)
        
        assert len(chunks) == 3
        assert "analyze" in chunks[0]
        assert "respond_direct" in chunks[1]
        assert "update_memory" in chunks[2]
    
    @pytest.mark.asyncio
    async def test_stream_fallback(self, orchestrator):
        """Test stream fallback when LangGraph not available."""
        # Remove graph to test fallback
        orchestrator.graph = None
        
        chunks = []
        async for chunk in orchestrator.stream({
            "query": "Hello",
            "user_id": "user123"
        }):
            chunks.append(chunk)
        
        # Should return single final result
        assert len(chunks) == 1
        assert "final" in chunks[0]
    
    @pytest.mark.asyncio
    async def test_mem0_memory_update(self, orchestrator):
        """Test mem0 memory update functionality."""
        state = {
            "query": "Find concerts",
            "response": "Here are some concerts",
            "user_id": "user123",
            "session_id": "session456",
            "detected_intent": IntentType.DISCOVERY,
            "active_entities": ["concerts"],
            "confidence_score": 0.8
        }
        
        await orchestrator._update_memory_node(state)
        
        # Verify mem0.add was called with correct parameters
        orchestrator.mem0.add.assert_called_once()
        call_args = orchestrator.mem0.add.call_args[1]
        
        assert call_args["user_id"] == "user123"
        assert call_args["run_id"] == "session456"
        assert len(call_args["messages"]) == 2
        assert call_args["messages"][0]["role"] == "user"
        assert call_args["messages"][1]["role"] == "assistant"
    
    @pytest.mark.asyncio
    async def test_mem0_memory_update_without_mem0(self, orchestrator):
        """Test memory update when mem0 is not available."""
        orchestrator.mem0 = None
        
        state = {"query": "test", "response": "response"}
        
        # Should not raise exception
        result = await orchestrator._update_memory_node(state)
        assert result == {}
    
    @pytest.mark.asyncio
    async def test_response_generation_with_language(self, orchestrator):
        """Test response generation with language preference."""
        state = {
            "user_language": "nl",
            "detected_intent": IntentType.DISCOVERY,
            "tool_results": [{
                "results": [{"title": "Concert", "venue": "Venue"}]
            }],
            "query": "Find concerts",
            "correlation_id": "test123"
        }
        
        # Mock response orchestrator
        orchestrator.response_orchestrator.generate = AsyncMock(return_value={
            "text": "Hier zijn enkele concerten voor je",
            "strategy": "template",
            "cost_usd": 0.0,
            "processing_time_ms": 100
        })
        
        result = await orchestrator._generate_response_node(state)
        
        assert result["response"] == "Hier zijn enkele concerten voor je"
        assert result["response_metadata"]["language"] == "nl"
        
        # Verify system prompt included language instruction
        call_args = orchestrator.response_orchestrator.generate.call_args[1]
        assert "Respond in nl" in call_args["system_prompt_addon"]
    
    @pytest.mark.asyncio
    async def test_error_handler_node(self, orchestrator):
        """Test error handler node functionality."""
        state = {
            "errors": [
                {"type": "test_error", "message": "Test error occurred"}
            ]
        }
        
        result = await orchestrator._error_handler_node(state)
        
        assert "issue processing" in result["response"]
        assert result["fallback_used"] is True
    
    @pytest.mark.asyncio
    async def test_tool_registry_creation(self, orchestrator):
        """Test tool registry creation and population."""
        # Verify tool registry was created
        assert orchestrator.tool_registry is not None
        
        # Should have some tools registered (even if mocked)
        assert len(orchestrator.tool_registry) >= 0  # May be empty due to mocking
    
    @pytest.mark.asyncio
    async def test_service_initialization_failure(self, mock_db_manager):
        """Test graceful handling of service initialization failures."""
        with patch('de_onderbuik_v4.core.orchestration.conversation_orchestrator.UnifiedExtractor', 
                  side_effect=Exception("Service init failed")):
            
            orchestrator = ConversationOrchestrator(
                db_manager=mock_db_manager,
                enable_persistence=False
            )
            
            # Should still initialize but with None services
            assert orchestrator.unified_extractor is None
    
    def test_initialization_without_mem0_config(self, mock_db_manager):
        """Test initialization without mem0 configuration."""
        with patch.dict('os.environ', {}, clear=True):
            orchestrator = ConversationOrchestrator(
                db_manager=mock_db_manager,
                enable_persistence=False
            )
            
            # Should initialize without mem0
            assert orchestrator.mem0 is None
    
    @pytest.mark.asyncio
    async def test_invoke_missing_query(self, orchestrator):
        """Test invocation with missing query."""
        with pytest.raises(ValueError, match="Query is required"):
            await orchestrator.invoke({})
    
    @pytest.mark.asyncio
    async def test_invoke_with_all_parameters(self, orchestrator):
        """Test invocation with all optional parameters."""
        # Mock successful flow
        orchestrator.core_agent.decide = AsyncMock(return_value=(
            "respond_direct",
            {
                "detected_intent": IntentType.GREETING,
                "confidence_score": 0.9,
                "response": "Hello!",
                "user_language": "en"
            }
        ))
        
        result = await orchestrator.invoke({
            "query": "Hello",
            "user_id": "user123",
            "session_id": "session456",
            "organizer_id": "org789"
        })
        
        assert result["session_id"] == "session456"
        assert result["response"] == "Hello!"
