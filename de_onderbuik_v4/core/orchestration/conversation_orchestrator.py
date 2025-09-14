"""
Conversation Orchestrator - LangGraph with mem0 Memory Layer

Purpose:
    Central orchestrator using mem0 for ALL memory operations.
    Dramatically simplified compared to distributed memory management.

Critical Components:
    - ConversationOrchestrator: Main with mem0
    - mem0: Handles ALL memory operations
    - LangGraph: Graph state machine
    - Streaming: Real-time event streaming

Navigation Guide:
    1. Start with __init__ that sets up mem0 and LangGraph
    2. See simplified node implementations
    3. Check how mem0 replaces multiple managers
    4. Review the dramatic code reduction

Design Decisions:
    - mem0 handles ALL memory operations
    - No custom memory managers needed
    - LangGraph for orchestration only
    - mem0 handles conversation persistence

Dependencies:
    - Used by: api/main_app.py
    - Depends on: mem0ai, langgraph, langgraph-checkpoint-sqlite
    - External: mem0 API (or self-hosted), ChromaDB

Major Simplifications:
    - No ConversationManager needed (mem0)
    - No ContextBuilder needed (mem0.search)
    - No ProfileManager needed (mem0)
    - No SessionManager needed (mem0 run_id)
    - No MemorySynthesizer (mem0 infer=True)
    - No HistorySearcher (mem0.search)
    - No PreferenceLearner (mem0 automatic)

Example Usage:
    orchestrator = ConversationOrchestrator(db_manager)
    result = await orchestrator.invoke({
        "query": "Find jazz concerts",
        "user_id": "user123"
    })

Performance Notes:
    - Graph compilation: <1s (one-time)
    - State transitions: <1ms
    - mem0 operations: 10-50ms
    - Total latency: dominated by tool execution
"""

import os
import asyncio
import uuid
from typing import AsyncIterator, Optional, Dict, Any, List
from datetime import datetime

# Required LangGraph components
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

# Required mem0 components
from mem0 import Memory, MemoryClient

from .state import AppState, InputState, OutputState, create_initial_state, extract_output_state
from .nodes import CoreAgent
from .nodes.tool_executor import ToolExecutor
from .tools import ToolRegistry, create_default_registry
from ..observability.structured_logger import get_logger
from ..response.orchestrator import ResponseOrchestrator


class ConversationOrchestrator:
    """Simplified orchestrator with mem0 handling all memory."""

    def __init__(self,
                 db_manager,
                 llm_service=None,
                 enable_persistence=True,
                 mem0_config=None,
                 checkpoint_db="conversations.db"):
        """
        Initialize with mem0 replacing most components.

        @param db_manager: ChromaDB manager (for non-memory operations)
        @type db_manager: ChromaDBManager
        @param llm_service: Optional LLM service
        @type llm_service: Optional[Any]
        @param enable_persistence: Enable graph checkpointing
        @type enable_persistence: bool
        @param mem0_config: mem0 configuration override
        @type mem0_config: Optional[Dict]
        @param checkpoint_db: SQLite database for conversation persistence
        @type checkpoint_db: str
        """
        self.db_manager = db_manager
        self.logger = get_logger(__name__)

        # Initialize mem0 - replaces ALL memory managers
        self.mem0 = self._initialize_mem0(mem0_config)

        # Configure graph checkpointing for conversation persistence
        self.enable_persistence = enable_persistence
        # Use memory checkpointer for now (SQLite has compatibility issues)
        self.checkpointer = MemorySaver()
        self.logger.info("Using memory checkpointer (thread-based persistence)")

        # Only keep essential services
        self.response_orchestrator = ResponseOrchestrator(llm_service)

        # Initialize service components that still handle non-memory operations
        self._initialize_services()

        # Initialize simplified components
        self.tool_registry = self._create_tool_registry()
        self.core_agent = CoreAgent(
            pattern_classifier=self._get_pattern_classifier(),
            mem0_client=self.mem0,
            llm_client=llm_service
        )
        self.tool_executor = ToolExecutor(self.tool_registry)

        # Create graph
        self.graph = self._create_graph()

    def _initialize_mem0(self, config: Optional[Dict] = None) -> Memory:
        """Initialize mem0 client."""

        try:
            if config:
                # Use provided configuration
                return Memory(config)
            elif os.getenv('MEM0_USE_LOCAL'):
                # Self-hosted configuration
                config = {
                    "vector_store": {
                        "provider": "chromadb",
                        "config": {
                            "collection_name": "mem0_memories",
                            "client": self.db_manager.client
                        }
                    }
                }
                # Add graph store if Neo4j configured
                if os.getenv('NEO4J_URI'):
                    config["graph_store"] = {
                        "provider": "neo4j",
                        "config": {
                            "uri": os.getenv('NEO4J_URI'),
                            "username": os.getenv('NEO4J_USERNAME'),
                            "password": os.getenv('NEO4J_PASSWORD')
                        }
                    }
                return Memory(config)
            else:
                # Cloud API - load environment variables first
                from dotenv import load_dotenv
                load_dotenv()
                
                api_key = os.getenv('MEM0_API_KEY')
                if api_key:
                    self.logger.info(f"Initializing mem0 with API key (length: {len(api_key)})")
                    return MemoryClient(api_key=api_key)
                else:
                    self.logger.warning("MEM0_API_KEY not found - memory features disabled")
                    return None

        except Exception as e:
            self.logger.error(f"Failed to initialize mem0: {e}", exc_info=True)
            return None

    def _initialize_services(self):
        """Initialize non-memory services that are still needed."""
        try:
            # Services that still handle non-memory operations
            from ..extraction.unified import UnifiedExtractor
            from ..queue.queue_service import QueueService
            from ..enrichment.pipeline_orchestrator import EnrichmentOrchestrator
            from ..services.service_registry import ServiceRegistry
            from ..ingestion.semantic_ingestion import SemanticIngestionPipeline

            self.unified_extractor = UnifiedExtractor()
            self.queue_service = QueueService(self.db_manager)
            self.service_registry = ServiceRegistry.get_instance()
            
            # Initialize enrichment orchestrator
            self.enrichment_orchestrator = EnrichmentOrchestrator(
                cache=self.db_manager.get_collection('enrichment_cache'),
                chromadb=self.db_manager
            )
            
            # Initialize ingestion pipeline
            self.ingestion_pipeline = SemanticIngestionPipeline(self.db_manager)
            
        except Exception as e:
            self.logger.error(f"Failed to initialize services: {e}", exc_info=True)
            # Set fallback None values
            self.unified_extractor = None
            self.queue_service = None
            self.service_registry = None
            self.enrichment_orchestrator = None
            self.ingestion_pipeline = None

    def _get_pattern_classifier(self):
        """Get pattern classifier for intent detection."""
        try:
            from ..classification.pattern_classifier import PatternClassifier
            return PatternClassifier()
        except Exception as e:
            self.logger.warning(f"Pattern classifier not available: {e}")
            return None

    def _create_tool_registry(self) -> ToolRegistry:
        """Create and populate tool registry with all available tools."""
        try:
            # Create registry with available services
            return create_default_registry(
                search_engine=getattr(self, 'search_engine', None),
                result_ranker=getattr(self, 'result_ranker', None),
                cache_manager=self.db_manager.get_collection('response_cache'),
                enrichment_orchestrator=self.enrichment_orchestrator,
                service_registry=self.service_registry,
                cost_manager=getattr(self, 'cost_manager', None),
                ingestion_pipeline=self.ingestion_pipeline,
                unified_extractor=self.unified_extractor,
                queue_service=self.queue_service
            )
        except Exception as e:
            self.logger.error(f"Failed to create tool registry: {e}", exc_info=True)
            return ToolRegistry()  # Empty registry as fallback

    def _create_graph(self) -> Optional[StateGraph]:
        """
        Create simplified LangGraph with mem0 handling memory.

        Features:
        1. Separate input/output schemas for clean API
        2. mem0 handles ALL memory operations
        3. Dramatically simplified node structure
        """

        try:
            # Create graph with distinct schemas
            graph = StateGraph(AppState)

            # Simplified node structure - mem0 handles context and language
            graph.add_node("analyze", self._analyze_node)
            graph.add_node("execute_tool", self._execute_tool_node)
            graph.add_node("clarify", self._clarification_node)
            graph.add_node("respond_direct", self._direct_response_node)
            graph.add_node("handle_error", self._error_handler_node)
            graph.add_node("generate_response", self._generate_response_node)
            graph.add_node("update_memory", self._update_memory_node)

            # Simplified edges - no translation needed!
            graph.add_edge(START, "analyze")

            # Conditional edges based on core agent decision
            graph.add_conditional_edges(
                "analyze",
                self._route_from_analyze,
                {
                    "execute_tool": "execute_tool",
                    "clarify": "clarify",
                    "respond_direct": "respond_direct",
                    "handle_error": "handle_error"
                }
            )

            # Response flow
            graph.add_edge("execute_tool", "generate_response")
            graph.add_edge("clarify", "generate_response")
            graph.add_edge("respond_direct", "update_memory")
            graph.add_edge("handle_error", "generate_response")
            graph.add_edge("generate_response", "update_memory")
            graph.add_edge("update_memory", END)

            # Compile with checkpointing and modern features
            compile_kwargs = {"checkpointer": self.checkpointer}
            
            # Add interrupts for human-in-the-loop
            compile_kwargs["interrupt_before"] = ["clarify"]
            
            return graph.compile(**compile_kwargs)

        except Exception as e:
            self.logger.error(f"Failed to create graph: {e}", exc_info=True)
            return None

    async def _analyze_node(self, state: AppState) -> Dict[str, Any]:
        """Analyze node using core agent."""
        try:
            decision_result = await self.core_agent.decide(state)
            # Store routing decision for conditional edge
            updates = decision_result.state_updates.copy()
            updates["_next_node"] = decision_result.next_node
            return updates
        except Exception as e:
            self.logger.error(f"Analysis failed: {e}", exc_info=True)
            return {
                "_next_node": "handle_error",
                "errors": [{
                    "type": "analysis_error",
                    "message": str(e),
                    "timestamp": datetime.now().isoformat()
                }]
            }

    def _route_from_analyze(self, state: AppState) -> str:
        """Route from analyze node based on decision."""
        return state.get("_next_node", "handle_error")

    async def _execute_tool_node(self, state: AppState) -> Dict[str, Any]:
        """Execute selected tool."""
        try:
            execution_result = await self.tool_executor.execute(state)
            return execution_result.to_dict()
        except Exception as e:
            self.logger.error(f"Tool execution failed: {e}", exc_info=True)
            return {
                "errors": [{
                    "type": "tool_execution_error",
                    "message": str(e),
                    "timestamp": datetime.now().isoformat()
                }]
            }

    async def _clarification_node(self, state: AppState) -> Dict[str, Any]:
        """Handle clarification requests."""
        return {
            "response": state.get("response", "Could you please provide more details?")
        }

    async def _direct_response_node(self, state: AppState) -> Dict[str, Any]:
        """Handle direct responses (like greetings)."""
        return {}  # Response already set by core agent

    async def _error_handler_node(self, state: AppState) -> Dict[str, Any]:
        """Handle errors gracefully."""
        errors = state.get("errors", [])
        error_msg = "I encountered an issue processing your request. Please try again."
        
        if errors:
            self.logger.error(f"Handling {len(errors)} errors in conversation")
        
        return {
            "response": error_msg,
            "fallback_used": True
        }

    async def _generate_response_node(self, state: AppState) -> Dict[str, Any]:
        """Generate response using ResponseOrchestrator."""
        try:
            # Get user's language preference
            user_language = state.get('user_language', 'en')

            # Determine query complexity for response strategy
            query_type = "simple"
            detected_intent = state.get('detected_intent')
            
            # Handle both IntentType enum and string values
            intent_value = None
            if hasattr(detected_intent, 'value'):
                intent_value = detected_intent.value
            elif isinstance(detected_intent, str):
                intent_value = detected_intent
            
            if intent_value == "greeting":
                query_type = "greeting"
            elif state.get('errors') or state.get('fallback_used'):
                query_type = "error"

            # Prepare context for response generation
            tool_results = state.get('tool_results', [])
            events = []
            if tool_results:
                for result in tool_results:
                    if isinstance(result, dict) and 'results' in result:
                        events.extend(result['results'])

            response_context = {
                'location': state.get('user_preferences', {}).get('city', 'your area'),
                'date': 'today',
                'venue': None,
                'events': events,
                'language_instruction': f"Respond in {user_language}"
            }

            # Generate response
            if query_type == "error":
                response_result = {
                    "text": state.get("response", "I encountered an issue. Please try again."),
                    "strategy": "template",
                    "cost_usd": 0.0,
                    "processing_time_ms": 0
                }
            else:
                response_result = await self.response_orchestrator.generate(
                    query_type=query_type,
                    events=events,
                    context=response_context,
                    correlation_id=state.get('correlation_id', ''),
                    system_prompt_addon=f"Respond in {user_language}. User query was: {state.get('query')}"
                )

            return {
                'response': response_result.get("text", response_result),
                'response_metadata': {
                    'strategy': response_result.get("strategy", "unknown"),
                    'cost_usd': response_result.get("cost_usd", 0.0),
                    'processing_time_ms': response_result.get("processing_time_ms", 0),
                    'language': user_language
                }
            }

        except Exception as e:
            self.logger.error(f"Response generation failed: {e}", exc_info=True)
            return {
                "response": "I apologize, but I'm having trouble generating a response right now.",
                "response_metadata": {"error": str(e)}
            }

    async def _update_memory_node(self, state: AppState) -> Dict[str, Any]:
        """Simplified memory update with mem0."""
        if not self.mem0:
            return {}

        try:
            # mem0 handles everything with a single add() call
            messages = [
                {"role": "user", "content": state.get('query', '')},
                {"role": "assistant", "content": state.get('response', '')}
            ]

            # Add with automatic extraction (infer=True by default)
            if hasattr(self.mem0, 'add'):
                detected_intent = state.get('detected_intent')
                intent_value = None
                if hasattr(detected_intent, 'value'):
                    intent_value = detected_intent.value
                elif isinstance(detected_intent, str):
                    intent_value = detected_intent
                
                self.mem0.add(
                    messages=messages,
                    user_id=state.get('user_id'),
                    run_id=state.get('session_id'),  # Session context
                    metadata={
                        'intent': intent_value,
                        'entities': state.get('active_entities', []),
                        'confidence': state.get('confidence_score')
                    }
                )

            # mem0 handles synthesis, preference learning, etc. automatically!
            return {}

        except Exception as e:
            self.logger.warning(f"Memory update failed: {e}", exc_info=True)
            return {}

    async def invoke(self, initial_state: Dict) -> Dict:
        """
        Invoke without persistence (stateless).

        Use for one-off queries without conversation history.
        """
        if not initial_state.get('query'):
            raise ValueError("Query is required")

        # Create proper AppState
        app_state = create_initial_state(
            query=initial_state['query'],
            user_id=initial_state.get('user_id'),
            session_id=initial_state.get('session_id'),
            organizer_id=initial_state.get('organizer_id')
        )

        if self.graph:
            # Use LangGraph with thread_id if persistence enabled
            if self.enable_persistence:
                # Generate thread_id for stateless calls
                thread_id = f"stateless_{app_state.get('user_id', 'unknown')}_{uuid.uuid4()}"
                config = {"configurable": {"thread_id": thread_id}}
                result = await self.graph.ainvoke(app_state, config)
            else:
                result = await self.graph.ainvoke(app_state)
            return extract_output_state(result)
        else:
            # Fallback orchestration
            return await self._fallback_orchestration(app_state)

    async def _fallback_orchestration(self, state: AppState) -> Dict:
        """Fallback orchestration when LangGraph is not available."""
        try:
            # Simple sequential processing
            # 1. Analyze
            decision_result = await self.core_agent.decide(state)
            state.update(decision_result.state_updates)
            
            # 2. Execute based on decision
            if decision_result.next_node == "execute_tool":
                execution_result = await self.tool_executor.execute(state)
                state.update(execution_result.to_dict())
            
            # 3. Generate response
            response_updates = await self._generate_response_node(state)
            state.update(response_updates)
            
            # 4. Update memory
            await self._update_memory_node(state)
            
            return extract_output_state(state)
            
        except Exception as e:
            self.logger.error(f"Fallback orchestration failed: {e}", exc_info=True)
            return {
                "response": "I encountered an error processing your request.",
                "response_metadata": {"error": str(e)},
                "session_id": state.get("session_id", ""),
                "detected_intent": "error",
                "confidence_score": 0.0,
                "language_used": "en"
            }

    async def stream(self, initial_state: Dict) -> AsyncIterator[Dict]:
        """
        Stream results as nodes complete.

        Yields:
            Dict with node name and output
        """
        if not self.graph:
            # Fallback - return single result
            result = await self.invoke(initial_state)
            yield {"final": result}
            return

        app_state = create_initial_state(
            query=initial_state['query'],
            user_id=initial_state.get('user_id'),
            session_id=initial_state.get('session_id'),
            organizer_id=initial_state.get('organizer_id')
        )

        try:
            # Always provide thread_id for modern LangGraph
            thread_id = f"stream_{app_state.get('user_id', 'unknown')}_{uuid.uuid4()}"
            config = {"configurable": {"thread_id": thread_id}}
            
            async for chunk in self.graph.astream(app_state, config):
                # Each chunk is {node_name: node_output}
                yield chunk
        except Exception as e:
            self.logger.error(f"Streaming failed: {e}", exc_info=True)
            yield {"error": str(e)}

    async def invoke_with_history(self,
                                 initial_state: Dict,
                                 thread_id: str) -> Dict:
        """
        Invoke with conversation history (stateful).

        Thread ID enables:
        - Conversation continuity across sessions
        - State recovery after interruptions
        - Multi-turn context preservation

        @param initial_state: Query and user info
        @type initial_state: Dict
        @param thread_id: Unique conversation thread identifier
        @type thread_id: str
        @return: Response with full conversation context
        @rtype: Dict
        """
        if not initial_state.get('query'):
            raise ValueError("Query is required")

        # Create proper AppState
        app_state = create_initial_state(
            query=initial_state['query'],
            user_id=initial_state.get('user_id'),
            session_id=initial_state.get('session_id'),
            organizer_id=initial_state.get('organizer_id')
        )

        if self.graph:
            # Use LangGraph with thread-based persistence
            config = {"configurable": {"thread_id": thread_id}}
            result = await self.graph.ainvoke(app_state, config)
            return extract_output_state(result)
        else:
            # Fallback orchestration
            return await self._fallback_orchestration(app_state)

    async def stream_with_history(self,
                                 initial_state: Dict,
                                 thread_id: str) -> AsyncIterator[Dict]:
        """
        Stream results with conversation history.

        @param initial_state: Query and user info
        @type initial_state: Dict
        @param thread_id: Unique conversation thread identifier
        @type thread_id: str
        @return: Stream of conversation updates
        @rtype: AsyncIterator[Dict]
        """
        app_state = create_initial_state(
            query=initial_state['query'],
            user_id=initial_state.get('user_id'),
            session_id=initial_state.get('session_id'),
            organizer_id=initial_state.get('organizer_id')
        )

        if self.graph:
            config = {"configurable": {"thread_id": thread_id}}
            try:
                async for chunk in self.graph.astream(app_state, config):
                    yield chunk
            except Exception as e:
                self.logger.error(f"Streaming with history failed: {e}", exc_info=True)
                yield {"error": str(e)}
        else:
            # Fallback - return single result
            result = await self._fallback_orchestration(app_state)
            yield {"final": result}

    async def get_conversation_state(self, thread_id: str) -> Optional[Dict]:
        """
        Get current conversation state for a thread.

        @param thread_id: Conversation thread identifier
        @type thread_id: str
        @return: Current conversation state or None
        @rtype: Optional[Dict]
        """
        if not self.graph or not self.enable_persistence:
            return None

        try:
            config = {"configurable": {"thread_id": thread_id}}
            state = await self.graph.aget_state(config)
            return state.values if state else None
        except Exception as e:
            self.logger.error(f"Failed to get conversation state: {e}", exc_info=True)
            return None

    async def update_conversation_state(self,
                                       thread_id: str,
                                       updates: Dict) -> bool:
        """
        Update conversation state directly.

        @param thread_id: Conversation thread identifier
        @type thread_id: str
        @param updates: State updates to apply
        @type updates: Dict
        @return: True if update succeeded
        @rtype: bool
        """
        if not self.graph or not self.enable_persistence:
            return False

        try:
            config = {"configurable": {"thread_id": thread_id}}
            await self.graph.aupdate_state(config, updates)
            return True
        except Exception as e:
            self.logger.error(f"Failed to update conversation state: {e}", exc_info=True)
            return False
