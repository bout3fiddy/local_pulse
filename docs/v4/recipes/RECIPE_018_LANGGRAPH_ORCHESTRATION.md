# Recipe 018: LangGraph Orchestration with mem0 Memory Layer

**Objective**: Build a centralized LangGraph state machine with mem0 as the unified memory layer, providing cleaner orchestration, automatic memory management, and simplified architecture while dramatically reducing code complexity.

## Context

Instead of maintaining distributed memory management across multiple components (`session_manager.py`, `conversation_manager.py`, `profile_manager.py`, `preference_learner.py`, etc.), we'll use mem0 as a unified memory layer that automatically handles:

- Session and conversation state (via `run_id`)
- User profiles and preferences (via `user_id`) - including language preferences
- Tool-specific context (via `agent_id`)
- Automatic memory extraction and synthesis
- Entity relationships through graph memory
- Semantic search across all memory types

LangGraph provides the orchestration layer while mem0 handles ALL memory operations, eliminating the need for custom memory management code.

**Language Simplification**: Modern LLMs like Gemini 2.5 Flash handle multilingual queries natively. Instead of complex translation layers, we simply:

1. Store user's language preference in mem0
2. Pass the preference to the LLM
3. Let the model handle queries and responses in any language

**Key Simplifications with mem0**:

- **Single Memory API**: Replace 10+ memory managers with one mem0 client
- **Automatic Extraction**: No custom synthesis or preference learning logic needed
- **Built-in Memory Types**: Working, Factual, Episodic, and Semantic memory
- **Graph Relationships**: Automatic entity relationship tracking
- **Unified Search**: Single search API across all memory types

This recipe provides:

- Centralized conversation orchestration via LangGraph
- Unified memory management via mem0
- Automatic memory synthesis and preference learning
- Graph-based entity relationships
- Dramatic code reduction (~40% less code)
- Simplified debugging with single memory API
- Better performance through mem0's optimizations

## Architecture

```
┌──────────────────────────────────────────────────────┐
│           ConversationOrchestrator                   │
│         (LangGraph State Machine)                    │
│  - Single point of orchestration                     │
│  - Explicit state management                         │
│  - Observable transitions                            │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│                  AppState                            │
│            (Conversation State)                      │
│  - user_id, session_id, query                        │
│  - language, intent, tool selection                 │
│  - selected_tool, tool_params, tool_result           │
│  - response, error, metadata                         │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│                 mem0 Memory Layer                    │
│          (Unified Memory Management)                 │
│                                                      │
│  - Automatic memory extraction (infer=True)          │
│  - User memories (user_id)                          │
│  - Session context (run_id=session_id)              │
│  - Tool-specific memories (agent_id)                │
│  - Graph relationships (entities ↔ users ↔ events)  │
│  - Semantic search across all memories              │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│   Core Agent      │     │   Tool Executor      │
│ (Decision Node)   │     │ (Execution Node)     │
│                   │     │                      │
│ - Query mem0      │     │ - Load tool          │
│ - Select tool     │     │ - Execute            │
│ - Set parameters  │     │ - Update mem0        │
└────────┬──────────┘     └──────────┬───────────┘
         │                           │
         └─────────────┬─────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│               Tool Registry                          │
│            (Available Tools)                         │
└──────────────────────┬───────────────────────────────┘
                       │
     ┌─────────────────┼─────────────────┐
     │                 │                 │
┌────▼─────┐    ┌─────▼──────┐   ┌──────▼──────┐
│Discovery │    │ Organizer  │   │   Entity    │
│  Tool    │    │   Tool     │   │    Tool     │
│          │    │            │   │             │
│ Wraps:   │    │ Wraps:     │   │ Wraps:      │
│ - Search │    │ - Ingestion│   │ - Enrichment│
│ - Ranking│    │ - Queue    │   │ - Cache     │
└──────────┘    └────────────┘   └─────────────┘
```

## Implementation Steps

### Step 1: Install mem0 and Configure Memory Layer

Install mem0 and dependencies:

```bash
pip install mem0ai langgraph langchain-openai python-dotenv
```

Configure environment variables in `.env`:

```bash
# mem0 Configuration
MEM0_API_KEY=your-mem0-key  # Get from https://app.mem0.ai
```

### Step 2: Core State Definition with mem0 Integration

Create `de_onderbuik_v4/core/orchestration/state.py`:

```python
"""
Conversation State - LangGraph State with mem0 Memory Layer

Purpose:
    Defines conversation state with mem0 handling all memory operations.
    Simplified state without distributed memory management fields.

Critical Components:
    - AppState: Main state with Annotated fields and reducers
    - InputState: Schema for client input
    - OutputState: Schema for client output
    - MessagesState: Built-in chat message handling
    - mem0 integration for memory operations

Navigation Guide:
    1. Start with AppState for conversation flow state
    2. See InputState/OutputState for API contracts
    3. mem0 handles all memory persistence and retrieval

Design Decisions:
    - Simplified state - mem0 handles context and preferences
    - No custom memory fields - all in mem0
    - Command objects for clean control flow
    - Reducers for automatic state merging

Dependencies:
    - Used by: All orchestration components
    - Depends on: langgraph.graph.message, mem0
    - External: mem0 API or self-hosted instance
"""
```

**Simplified State Structure with mem0**:

```python
from typing import Annotated, Optional, List, Dict, Any
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage
import operator
from enum import Enum

class IntentType(Enum):
    """Possible user intents."""
    DISCOVERY = "discovery"
    ORGANIZER = "organizer"
    ENTITY_INFO = "entity_info"
    PROFILE_UPDATE = "profile_update"
    GREETING = "greeting"
    UNKNOWN = "unknown"

# Separate Input/Output schemas for clean API
class InputState(TypedDict):
    """Schema for graph input - what clients provide."""
    query: str  # Query in any language
    user_id: Optional[str]
    session_id: Optional[str]
    organizer_id: Optional[str]

class OutputState(TypedDict):
    """Schema for graph output - what clients receive."""
    response: str  # Response in user's preferred language
    response_metadata: Dict[str, Any]
    session_id: str
    detected_intent: str
    confidence_score: float
    language_used: str  # Language of the response

# Simplified internal state - mem0 handles memory
class AppState(TypedDict, total=False):
    """
    Simplified conversation state with mem0 handling memory.

    mem0 automatically manages:
    - User preferences (via user_id)
    - Session context (via run_id)
    - Conversation history (automatic extraction)
    - Entity relationships (graph memory)
    - Memory synthesis (automatic with infer=True)
    """
    # User context (for mem0 organization)
    user_id: Optional[str]
    session_id: Optional[str]  # Maps to mem0 run_id
    correlation_id: Optional[str]
    organizer_id: Optional[str]

    # Language preference (from mem0)
    user_language: Optional[str]  # User's preferred language

    # Messages with built-in reducer
    messages: Annotated[List[AnyMessage], add_messages]

    # Query information
    query: str  # User query in any language

    # Intent and routing
    detected_intent: Optional[IntentType]
    confidence_score: Optional[float]

    # Tool execution
    tool_calls: Annotated[List[Dict[str, Any]], operator.add]
    tool_results: Annotated[List[Any], operator.add]
    selected_tool: Optional[str]
    tool_params: Optional[Dict[str, Any]]

    # Response
    response: Optional[str]
    response_metadata: Optional[Dict[str, Any]]
    processing_time_ms: Optional[int]

    # Error handling
    errors: Annotated[List[Dict[str, Any]], operator.add]
    fallback_used: Optional[bool]

    # mem0 handles all context/memory - we just track current entities
    active_entities: Annotated[List[str], operator.add]

# Alternative: Extend MessagesState for simpler chat apps
from langgraph.graph import MessagesState

class ChatState(MessagesState):
    """
    Minimal chat state - mem0 handles everything else.
    LLM handles multilingual natively.
    """
    user_id: Optional[str]
    session_id: Optional[str]  # Maps to mem0 run_id
    user_language: Optional[str]  # From mem0 preferences
    detected_intent: Optional[IntentType]
    tool_results: Annotated[List[Any], operator.add]
```

### Step 3: Core Agent with mem0 Context

Create `de_onderbuik_v4/core/orchestration/nodes/core_agent.py`:

```python
"""
Core Agent - Decision Node with mem0 Memory Context

Purpose:
    Analyzes queries using mem0 context and routes with Command objects.
    All memory operations delegated to mem0 for simplicity.

Critical Components:
    - CoreAgent: Main decision class using mem0
    - mem0 client: Retrieves relevant memories
    - Command: Control flow with state updates
    - IntentClassifier: Determines user intent

Navigation Guide:
    1. Start with decide() that queries mem0
    2. See Command usage for control flow
    3. Check mem0.search() for context retrieval
    4. Review simplified routing logic

Design Decisions:
    - mem0 handles ALL memory operations
    - No custom context building needed
    - Pattern classifier for intent detection
    - Command pattern for clean routing

Dependencies:
    - Used by: ConversationOrchestrator
    - Depends on: mem0, langgraph.types.Command
    - External: mem0 API (or self-hosted)
"""
```

**Core Agent with mem0 Integration**:

```python
from typing import Literal, Tuple, Dict, Any
from langgraph.types import Command
from mem0 import Memory
from datetime import datetime

class CoreAgent:
    """Core decision agent using mem0 for all memory operations."""

    # Confidence thresholds
    CLARIFICATION_THRESHOLD = 0.6
    HIGH_CONFIDENCE_THRESHOLD = 0.85

    # Tool mappings
    TOOL_MAPPINGS = {
        IntentType.DISCOVERY: ("discovery_tool", 0.6),
        IntentType.ORGANIZER: ("organizer_tool", 0.8),
        IntentType.ENTITY_INFO: ("entity_tool", 0.7),
        IntentType.PROFILE_UPDATE: ("profile_tool", 0.8),
        IntentType.GREETING: ("greeting_node", 0.5),
    }

    def __init__(self, pattern_classifier, mem0_client: Memory, llm_client=None):
        """
        Initialize with mem0 replacing all memory components.

        Args:
            pattern_classifier: For intent classification
            mem0_client: Unified memory management
            llm_client: Optional LLM for complex queries
        """
        self.classifier = pattern_classifier
        self.mem0 = mem0_client
        self.llm_client = llm_client

    async def decide(self, state: AppState) -> Command[Literal[
        "execute_tool", "clarify", "respond_direct", "handle_error"
    ]]:
        """
        Make routing decision using mem0 for context.

        mem0 automatically provides:
        - User preferences and history
        - Session context
        - Entity relationships
        - Past similar conversations
        """
        try:
            # Get context from mem0 (replaces all context building)
            context = await self._get_mem0_context(state)

            # Classify intent with confidence
            intent, confidence = await self._classify_intent(
                state['query'],
                context
            )

            # Low confidence - need clarification
            if confidence < self.CLARIFICATION_THRESHOLD:
                return Command(
                    update={
                        "detected_intent": intent,
                        "confidence_score": confidence,
                        "messages": [
                            AIMessage(
                                content="I need clarification on your request.",
                                metadata={"needs_clarification": True}
                            )
                        ]
                    },
                    goto="clarify"
                )

            # High confidence greeting - direct response
            if intent == IntentType.GREETING and confidence > self.HIGH_CONFIDENCE_THRESHOLD:
                greeting = self._generate_personalized_greeting(context)
                return Command(
                    update={
                        "detected_intent": intent,
                        "confidence_score": confidence,
                        "response": greeting
                    },
                    goto="respond_direct"
                )

            # Normal tool execution flow
            tool_name, params = await self._prepare_tool_execution(
                intent, state, context
            )

            return Command(
                update={
                    "detected_intent": intent,
                    "confidence_score": confidence,
                    "selected_tool": tool_name,
                    "tool_params": params,
                    "tool_calls": [{"tool": tool_name, "params": params}]
                },
                goto="execute_tool"
            )

        except Exception as e:
            return Command(
                update={
                    "errors": [{
                        "type": "classification_error",
                        "message": str(e),
                        "timestamp": datetime.now().isoformat()
                    }],
                    "fallback_used": True
                },
                goto="handle_error"
            )

    async def _get_mem0_context(self, state: AppState) -> Dict[str, Any]:
        """
        Get context from mem0 - replaces all context building.

        mem0 automatically retrieves:
        - Relevant memories based on query
        - User preferences (including language)
        - Session context
        - Entity relationships
        """
        if not state.get('user_id'):
            return {"user_language": "en"}  # Default to English

        # Single mem0 search gets ALL relevant context
        memories = self.mem0.search(
            query=state['query'],
            user_id=state['user_id'],
            run_id=state.get('session_id'),  # Session-specific memories
            limit=20  # Get top 20 relevant memories
        )

        # Extract preferences including language
        preferences = self._extract_preferences_from_memories(memories)
        entities = self._extract_entities_from_memories(memories)

        # Extract language preference specifically
        user_language = preferences.get('language', 'en')

        # Check for explicit language statements in recent memories
        for memory in memories.get('results', []):
            if 'language' in memory.get('memory', '').lower():
                # Examples: "I prefer Dutch", "speak to me in French"
                if 'dutch' in memory['memory'].lower() or 'nederlands' in memory['memory'].lower():
                    user_language = 'nl'
                elif 'french' in memory['memory'].lower() or 'français' in memory['memory'].lower():
                    user_language = 'fr'
                elif 'spanish' in memory['memory'].lower() or 'español' in memory['memory'].lower():
                    user_language = 'es'
                # Add more as needed

        return {
            "memories": memories,
            "preferences": preferences,
            "entities": entities,
            "user_language": user_language,
            "has_history": len(memories) > 0
        }

    def _extract_preferences_from_memories(self, memories):
        """Extract user preferences from mem0 memories."""
        preferences = {}
        for memory in memories.get('results', []):
            # mem0 memories contain structured data
            if 'preference' in memory.get('memory', '').lower():
                # Parse preference from memory text
                # mem0 already extracted these during add()
                pass
        return preferences

    def _extract_entities_from_memories(self, memories):
        """Extract active entities from mem0 memories."""
        entities = []
        for memory in memories.get('results', []):
            # mem0 graph memory tracks entity relationships
            if 'metadata' in memory and 'entities' in memory['metadata']:
                entities.extend(memory['metadata']['entities'])
        return list(set(entities))  # Unique entities

    async def _classify_intent(self, query: str, context: Dict) -> Tuple[IntentType, float]:
        """Classify intent with mem0 context."""
        # Pattern-based classification first
        result = self.classifier.classify(query)

        # If low confidence and LLM available, use context
        if result.confidence < 0.7 and self.llm_client and context.get('memories'):
            # Enhanced classification with mem0 context
            llm_result = await self._llm_classify_with_context(query, context)
            if llm_result.confidence > result.confidence:
                return llm_result.intent, llm_result.confidence

        return result.intent, result.confidence

    async def _prepare_tool_execution(self,
                                     intent: IntentType,
                                     state: AppState,
                                     context: Dict) -> Tuple[str, Dict]:
        """Prepare tool with mem0-enriched parameters."""
        tool_name, _ = self.TOOL_MAPPINGS.get(
            intent,
            ("discovery_tool", 0.5)
        )

        # Extract parameters from query - model handles any language
        from core.extraction.unified import UnifiedExtractor
        extractor = UnifiedExtractor()
        query_result = await extractor.extract_query(state['query'])

        # Enrich with mem0 context including language
        params = query_result.model_dump() if query_result else {}
        params['user_preferences'] = context.get('preferences', {})
        params['entities'] = context.get('entities', [])
        params['has_history'] = context.get('has_history', False)
        params['user_language'] = context.get('user_language', 'en')
        params['query'] = state['query']  # Original query in user's language

        return tool_name, params

    def _generate_personalized_greeting(self, context: Dict) -> str:
        """Generate greeting using mem0 context."""
        if context.get('has_history'):
            return "Welcome back! How can I help you today?"
        return "Hello! How can I assist you with events today?"
```

### Step 4: Simplified Tool Executor

The Tool Executor remains largely unchanged as it handles tool execution, not memory management:

Create `de_onderbuik_v4/core/orchestration/nodes/tool_executor.py`:

```python
"""
Tool Executor - Execution Node with Retry Policies

Purpose:
    Executes tools with retry policies and timeout protection.
    mem0 handles memory updates separately.

Critical Components:
    - ToolExecutor: Main execution with retries
    - RetryPolicy: Configurable retry strategies
    - Send API: Parallel execution patterns

Design Decisions:
    - Tools focus on execution, not memory
    - mem0 handles all memory persistence
    - Retry policies for resilience
    - Send API for parallelism

Dependencies:
    - Used by: ConversationOrchestrator
    - Depends on: langgraph.pregel.retry
    - External: Tool-specific APIs
"""
```

**Tool Executor (unchanged from original)**:

```python
from langgraph.pregel.retry import RetryPolicy
from langgraph.types import Send, Command
import asyncio
from typing import List

class ToolExecutor:
    """Executes tools with retry policies and parallelism."""

    def __init__(self, tool_registry):
        """Initialize with registry and retry configuration."""
        self.registry = tool_registry

        # Configure retry policies for different scenarios
        self.network_retry = RetryPolicy(
            max_attempts=3,
            initial_interval=1.0,
            backoff_factor=2.0,
            max_interval=10.0,
            retry_on=(ConnectionError, TimeoutError)
        )

        self.api_retry = RetryPolicy(
            max_attempts=2,
            initial_interval=0.5,
            backoff_factor=1.5,
            retry_on=(ValueError,)  # API errors
        )

    async def execute(self, state: AppState) -> Dict[str, Any]:
        """
        Execute single tool with retry policy.

        Automatically retries on configured errors.
        """
        tool_name = state.get('selected_tool')
        params = state.get('tool_params', {})

        if not tool_name:
            return {"errors": [{"type": "missing_tool"}]}

        # Get tool and apply retry policy
        tool = self.registry.get(tool_name)

        # Wrap execution with retry policy
        execute_with_retry = self.network_retry.wrap(
            self._execute_tool
        )

        try:
            result = await execute_with_retry(tool, params)

            return {
                "tool_results": [result],
                "processing_time_ms": result.get('latency_ms')
            }

        except Exception as e:
            return {
                "errors": [{
                    "type": "execution_error",
                    "tool": tool_name,
                    "message": str(e)
                }],
                "fallback_used": True
            }

    async def execute_parallel(self, state: AppState) -> List[Send]:
        """
        Execute multiple tools in parallel using Send API.

        Example: Enrich multiple entities simultaneously.

        Returns:
            List of Send objects for parallel execution
        """
        entities = state.get('active_entities', [])

        if not entities:
            return []

        # Create Send commands for parallel execution
        sends = []
        for entity in entities:
            sends.append(
                Send(
                    "enrich_entity",  # Target node
                    {
                        "entity_id": entity['id'],
                        "entity_type": entity['type'],
                        "entity_data": entity.get('data', {}),
                        "user_preferences": state.get('user_preferences')
                    }
                )
            )

        return sends

    async def _execute_tool(self, tool, params: Dict) -> Dict:
        """Execute tool with timeout."""
        # Apply timeout
        timeout = params.pop('timeout', 30.0)

        try:
            result = await asyncio.wait_for(
                tool.run(**params),
                timeout=timeout
            )
            return result
        except asyncio.TimeoutError:
            raise TimeoutError(f"Tool execution exceeded {timeout}s")

class ParallelEnrichmentNode:
    """
    Node for parallel entity enrichment using Send API.

    Demonstrates map-reduce pattern for processing multiple entities.
    """

    def __init__(self, enrichment_orchestrator, service_registry):
        self.enricher = enrichment_orchestrator
        self.services = service_registry

    async def prepare_parallel_enrichment(self,
                                         state: AppState) -> List[Send]:
        """
        Prepare parallel enrichment tasks using Send.

        This enables the map phase of map-reduce:
        - Each entity processed independently
        - Results automatically aggregated via reducers
        """
        entities = state.get('active_entities', [])

        # Filter entities needing enrichment
        entities_to_enrich = [
            e for e in entities
            if not self._is_cached(e['id'])
        ]

        # Create Send for each entity
        return [
            Send(
                "enrich_single_entity",
                {
                    "entity": entity,
                    "services": ["tavily", "google_kg"],
                    "budget_usd": 0.01  # Per-entity budget
                }
            )
            for entity in entities_to_enrich
        ]

    async def enrich_single_entity(self, state: Dict) -> Dict:
        """
        Enrich a single entity (reduce phase).

        Called in parallel for each Send command.
        Results automatically aggregated via state reducers.
        """
        entity = state['entity']
        services = state['services']

        # Execute enrichment with cost tracking
        result = await self.enricher.enrich(
            entity_type=entity['type'],
            entity_data=entity['data'],
            services=services,
            budget_usd=state['budget_usd']
        )

        # Return result to be aggregated
        return {
            "tool_results": [result],  # Appended via reducer
            "active_entities": [entity['id']]  # Tracked
        }

    def _is_cached(self, entity_id: str) -> bool:
        """Check if entity is already enriched."""
        # Check cache implementation
        pass
```

### Step 4: Complete Tool Wrapper Implementation

This step provides complete implementations for wrapping existing functionality into LangGraph-compatible tools. Each tool follows the standard LangGraph tool pattern with proper error handling, logging, and state management.

#### Step 4a: Discovery Tool - Full Implementation

Create `de_onderbuik_v4/core/orchestration/tools/discovery_tool.py`:

```python
"""
Discovery Tool - Event Search Tool for LangGraph Orchestration

Purpose:
    Wraps existing search and ranking functionality to provide event
    discovery capabilities within the LangGraph orchestration framework.

Critical Components:
    - DiscoveryTool: Main tool class wrapping UnifiedSearchEngine
    - Cache integration for performance
    - User preference application
    - Result formatting for LangGraph state

Navigation Guide:
    1. Start with run() for main execution
    2. See _build_search_request() for query preparation
    3. Check _apply_user_preferences() for personalization
    4. Review _format_for_state() for LangGraph integration

Design Decisions:
    - Wrap existing search without modification
    - Cache results for repeated queries (30min TTL)
    - Apply user preferences from mem0
    - Return structured data for state updates

Dependencies:
    - Used by: ToolExecutor via ToolRegistry
    - Depends on: unified_search, result_ranker
    - External: None (wrapped services handle externals)
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
import hashlib
import json
from core.search.unified_search import UnifiedSearchEngine
from core.search.result_ranker import ResultRanker
from core.search.models import SearchRequest, SearchResult
from core.observability.structured_logger import get_logger

logger = get_logger(__name__)

class DiscoveryTool:
    """Event discovery tool wrapping search and ranking."""

    name = "discovery"
    description = "Search for events based on user criteria"

    # Tool metadata for LangGraph
    metadata = {
        "cost_per_call": 0.0,  # No external API cost
        "avg_latency_ms": 100,
        "requires_auth": False,
        "cacheable": True,
        "cache_ttl_seconds": 1800  # 30 minutes
    }

    def __init__(self, search_engine: UnifiedSearchEngine,
                 result_ranker: ResultRanker,
                 cache_manager=None):
        """
        Initialize Discovery Tool with search components.

        @param search_engine: Unified search engine
        @type search_engine: UnifiedSearchEngine
        @param result_ranker: Result ranking service
        @type result_ranker: ResultRanker
        @param cache_manager: Optional cache for results
        @type cache_manager: Optional[CacheManager]
        """
        self.search = search_engine
        self.ranker = result_ranker
        self.cache = cache_manager
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, query: str, filters: Dict = None,
                  user_preferences: Dict = None,
                  user_language: str = "en",
                  **kwargs) -> Dict[str, Any]:
        """
        Execute event discovery search - LangGraph compatible interface.

        @param query: Search query text (in any language)
        @type query: str
        @param filters: Optional search filters
        @type filters: Optional[Dict]
        @param user_preferences: User preferences from mem0
        @type user_preferences: Optional[Dict]
        @param user_language: User's preferred language
        @type user_language: str
        @return: Tool result for state update
        @rtype: Dict[str, Any]
        """
        start_time = datetime.now()

        try:
            # Generate cache key
            cache_key = self._generate_cache_key(query, filters, user_preferences)

            # Check cache
            if self.cache:
                cached_result = await self.cache.get(cache_key)
                if cached_result:
                    self.logger.info(f"Cache hit for query: {query[:50]}...")
                    return self._format_for_state(cached_result, cached=True)

            # Build search request
            search_request = self._build_search_request(query, filters, user_preferences)

            # Execute search
            search_results = await self.search.search(search_request)

            # Apply ranking with user preferences
            ranked_results = await self._apply_ranking(
                search_results,
                user_preferences,
                user_language
            )

            # Cache results
            if self.cache and ranked_results:
                await self.cache.set(
                    cache_key,
                    ranked_results,
                    ttl=self.metadata["cache_ttl_seconds"]
                )

            # Format for LangGraph state
            return self._format_for_state(
                ranked_results,
                processing_time_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

        except Exception as e:
            self.logger.error(f"Discovery tool failed: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "error_type": type(e).__name__,
                "results": [],
                "metadata": {
                    "query": query,
                    "timestamp": datetime.now().isoformat()
                }
            }

    def _generate_cache_key(self, query: str, filters: Dict, preferences: Dict) -> str:
        """Generate deterministic cache key."""
        key_data = {
            "query": query.lower().strip(),
            "filters": filters or {},
            "preferences": {
                k: v for k, v in (preferences or {}).items()
                if k in ["city", "price_range", "genres"]
            }
        }
        key_string = json.dumps(key_data, sort_keys=True)
        return f"discovery:{hashlib.sha256(key_string.encode()).hexdigest()}"

    def _build_search_request(self, query: str, filters: Dict, preferences: Dict) -> SearchRequest:
        """Build search request from parameters."""
        # Merge filters with user preferences
        merged_filters = filters or {}

        if preferences:
            if "city" in preferences and "location" not in merged_filters:
                merged_filters["location"] = preferences["city"]
            if "price_range" in preferences and "price" not in merged_filters:
                merged_filters["price"] = preferences["price_range"]

        return SearchRequest(
            query=query,
            filters=merged_filters,
            limit=kwargs.get("limit", 10),
            include_past_events=kwargs.get("include_past", False)
        )

    async def _apply_ranking(self, results: List[SearchResult],
                            preferences: Dict,
                            language: str) -> List[Dict]:
        """Apply ranking with user preferences."""
        if not results:
            return []

        # Use the result ranker with preferences
        ranking_context = {
            "user_preferences": preferences or {},
            "language": language,
            "time_context": datetime.now()
        }

        ranked = await self.ranker.rank(results, ranking_context)

        # Convert to dict format
        return [
            {
                "id": r.id,
                "title": r.title,
                "description": r.description,
                "date": r.date.isoformat() if r.date else None,
                "venue": r.venue,
                "location": r.location,
                "price": r.price,
                "score": r.relevance_score,
                "source": r.source
            }
            for r in ranked[:10]  # Top 10 results
        ]

    def _format_for_state(self, results: List[Dict],
                         cached: bool = False,
                         processing_time_ms: int = 0) -> Dict[str, Any]:
        """Format results for LangGraph state update."""
        return {
            "success": True,
            "results": results,
            "metadata": {
                "result_count": len(results),
                "cached": cached,
                "processing_time_ms": processing_time_ms,
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }
```

#### Step 4b: Enrichment Tool with Tavily - Full Implementation

Create `de_onderbuik_v4/core/orchestration/tools/enrichment_tool.py`:

```python
"""
Enrichment Tool - Entity Enrichment for LangGraph Orchestration

Purpose:
    Wraps the enrichment pipeline to provide comprehensive entity
    enrichment with external data sources including Tavily research.

Critical Components:
    - EnrichmentTool: Main tool wrapping EnrichmentOrchestrator
    - Tavily integration for deep research
    - Cost tracking and budget enforcement
    - Parallel enrichment support via Send API

Navigation Guide:
    1. Start with run() for single entity enrichment
    2. See prepare_parallel() for Send API integration
    3. Check _select_services() for cost-aware selection
    4. Review _format_enrichment() for state updates

Design Decisions:
    - Progressive enhancement based on budget
    - Tavily as premium service for high-value enrichment
    - Cache-first approach to minimize costs
    - Parallel execution for multiple entities

Dependencies:
    - Used by: ToolExecutor and Send API
    - Depends on: EnrichmentOrchestrator, ServiceRegistry
    - External: Tavily, Google KG, Google Places
"""

from typing import Dict, Any, Optional, List
from datetime import datetime
from core.enrichment.pipeline_orchestrator import EnrichmentOrchestrator
from core.services.service_registry import ServiceRegistry
from core.services.cost_manager import CostManager
from core.contracts.enrichment import EnrichmentRequest, EnrichmentResult
from core.observability.structured_logger import get_logger

logger = get_logger(__name__)

class EnrichmentTool:
    """Entity enrichment tool wrapping the enrichment pipeline."""

    name = "enrichment"
    description = "Enrich entities with external data sources including Tavily research"

    # Tool metadata for LangGraph
    metadata = {
        "cost_per_call": 0.001,  # Base cost, actual varies by services used
        "avg_latency_ms": 2000,  # Tavily can take 2-8 seconds
        "requires_auth": True,
        "cacheable": True,
        "cache_ttl_seconds": 86400  # 24 hours
    }

    # Service costs for budget-aware selection
    SERVICE_COSTS = {
        "google_kg": 0.0,      # Free
        "musicbrainz": 0.0,    # Free
        "google_places": 0.017, # Paid
        "tavily": 0.008        # Paid (0.016 for advanced)
    }

    def __init__(self, enrichment_orchestrator: EnrichmentOrchestrator,
                 service_registry: ServiceRegistry,
                 cost_manager: CostManager):
        """
        Initialize enrichment tool.

        @param enrichment_orchestrator: Main enrichment pipeline
        @type enrichment_orchestrator: EnrichmentOrchestrator
        @param service_registry: External service management
        @type service_registry: ServiceRegistry
        @param cost_manager: Cost tracking and budgets
        @type cost_manager: CostManager
        """
        self.orchestrator = enrichment_orchestrator
        self.registry = service_registry
        self.cost_manager = cost_manager
        self.logger = get_logger(f"{__name__}.{self.__class__.__name__}")

    async def run(self, entity_type: str, entity_data: Dict,
                  budget_usd: float = 0.01,
                  use_tavily: bool = None,
                  search_query: Optional[str] = None,
                  **kwargs) -> Dict[str, Any]:
        """
        Execute entity enrichment - LangGraph compatible interface.

        @param entity_type: Type of entity (event/venue/artist)
        @type entity_type: str
        @param entity_data: Entity information to enrich
        @type entity_data: Dict
        @param budget_usd: Maximum budget for enrichment
        @type budget_usd: float
        @param use_tavily: Force Tavily usage (None=auto based on budget)
        @type use_tavily: Optional[bool]
        @param search_query: Optional override for Tavily search query
        @type search_query: Optional[str]
        @return: Enriched entity data for state update
        @rtype: Dict[str, Any]
        """
        start_time = datetime.now()

        try:
            # Check remaining budget
            if not await self.cost_manager.check_budget(budget_usd):
                return self._format_error("Budget exceeded", entity_data)

            # Select services based on budget and preferences
            services = self._select_services(budget_usd, use_tavily, entity_type)

            # Build enrichment request
            request = EnrichmentRequest(
                entity_type=entity_type,
                entity_name=entity_data.get("name", ""),
                entity_data=entity_data,
                services=services,
                budget_usd=budget_usd,
                search_query=search_query  # Pass Tavily override if provided
            )

            # Execute enrichment
            result = await self.orchestrator.enrich(request)

            # Track costs
            await self.cost_manager.track_usage(
                service="enrichment",
                cost=result.total_cost,
                metadata={
                    "entity_type": entity_type,
                    "services_used": result.sources,
                    "tavily_used": "tavily" in result.sources
                }
            )

            # Format for LangGraph state
            return self._format_enrichment(
                result,
                processing_time_ms=int((datetime.now() - start_time).total_seconds() * 1000)
            )

        except Exception as e:
            self.logger.error(f"Enrichment failed for {entity_type}: {e}", exc_info=True)
            return self._format_error(str(e), entity_data)

    def _select_services(self, budget: float, use_tavily: Optional[bool],
                        entity_type: str) -> List[str]:
        """Select services based on budget and requirements."""
        services = []
        remaining_budget = budget

        # Always try free services first
        services.extend(["google_kg", "musicbrainz"])

        # Add Google Places if budget allows (venues/events)
        if remaining_budget >= self.SERVICE_COSTS["google_places"]:
            if entity_type in ["venue", "event"]:
                services.append("google_places")
                remaining_budget -= self.SERVICE_COSTS["google_places"]

        # Add Tavily if requested or if high budget
        if use_tavily is True or (use_tavily is None and remaining_budget >= self.SERVICE_COSTS["tavily"]):
            services.append("tavily")
            self.logger.info(f"Including Tavily for {entity_type} enrichment (budget: ${remaining_budget:.3f})")

        return services

    def _format_enrichment(self, result: EnrichmentResult,
                          processing_time_ms: int = 0) -> Dict[str, Any]:
        """Format enrichment result for LangGraph state."""
        enriched_data = result.enriched_data.copy()

        # Add Tavily-specific data if present
        if "tavily" in result.sources:
            tavily_data = enriched_data.get("tavily_research", {})
            if tavily_data:
                enriched_data["research_summary"] = tavily_data.get("research_summary", "")
                enriched_data["ticket_links"] = tavily_data.get("ticket_links", [])
                enriched_data["reviews"] = tavily_data.get("reviews", [])
                enriched_data["sources"] = tavily_data.get("sources", [])

        return {
            "success": True,
            "entity_type": result.entity_type,
            "enriched_data": enriched_data,
            "metadata": {
                "sources_used": result.sources,
                "confidence": result.confidence,
                "cost_usd": result.total_cost,
                "processing_time_ms": processing_time_ms,
                "cached": result.from_cache,
                "tavily_used": "tavily" in result.sources,
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }

    def _format_error(self, error: str, entity_data: Dict) -> Dict[str, Any]:
        """Format error response."""
        return {
            "success": False,
            "error": error,
            "entity_data": entity_data,
            "metadata": {
                "timestamp": datetime.now().isoformat(),
                "tool": self.name
            }
        }

    async def prepare_parallel(self, entities: List[Dict],
                              budget_per_entity: float = 0.01) -> List[Dict]:
        """
        Prepare entities for parallel enrichment via Send API.

        @param entities: List of entities to enrich
        @type entities: List[Dict]
        @param budget_per_entity: Budget for each entity
        @type budget_per_entity: float
        @return: List of Send-ready parameters
        @rtype: List[Dict]
        """
        send_params = []

        for entity in entities:
            # Check if already cached
            cache_key = f"{entity['type']}:{entity.get('id', entity.get('name'))}"
            if self.orchestrator.cache:
                cached = await self.orchestrator.cache.get(cache_key)
                if cached:
                    continue  # Skip cached entities

            # Prepare parameters for Send
            params = {
                "entity_type": entity["type"],
                "entity_data": entity,
                "budget_usd": budget_per_entity,
                "use_tavily": budget_per_entity >= 0.008  # Auto-enable Tavily for higher budgets
            }
            send_params.append(params)

        return send_params
```

#### Step 4c: Additional Tool Wrappers

Create `de_onderbuik_v4/core/orchestration/tools/__init__.py`:

```python
"""
LangGraph Tool Wrappers

Purpose:
    Provides LangGraph-compatible tool wrappers for all existing services.
    Each tool follows the standard interface with run() method and metadata.

Available Tools:
    - DiscoveryTool: Event search and ranking
    - EnrichmentTool: Entity enrichment with Tavily
    - QueueTool: Async job management
    - OrganizerTool: Event ingestion
    - ProfileTool: User preference management
"""

from .discovery_tool import DiscoveryTool
from .enrichment_tool import EnrichmentTool
from .queue_tool import QueueTool
from .organizer_tool import OrganizerTool
from .profile_tool import ProfileTool

__all__ = [
    "DiscoveryTool",
    "EnrichmentTool",
    "QueueTool",
    "OrganizerTool",
    "ProfileTool"
]

# Tool registry for easy access
TOOL_CLASSES = {
    "discovery": DiscoveryTool,
    "enrichment": EnrichmentTool,
    "queue": QueueTool,
    "organizer": OrganizerTool,
    "profile": ProfileTool
}

def create_tool(tool_name: str, **kwargs):
    """
    Factory function to create tools.

    @param tool_name: Name of the tool to create
    @type tool_name: str
    @param kwargs: Tool-specific initialization parameters
    @return: Initialized tool instance
    """
    if tool_name not in TOOL_CLASSES:
        raise ValueError(f"Unknown tool: {tool_name}")

    tool_class = TOOL_CLASSES[tool_name]
    return tool_class(**kwargs)
```

#### Step 4d: Queue and Organizer Tools

Create `de_onderbuik_v4/core/orchestration/tools/queue_tool.py`:

```python
"""
Queue Tool - Asynchronous Job Management

Wraps the queue system for long-running operations.
"""

from typing import Dict, Any, Optional
from datetime import datetime
from core.queue.queue_service import QueueService
from core.queue.job_models import JobType, JobStatus

class QueueTool:
    """Async job management tool."""

    name = "queue"
    description = "Submit and monitor asynchronous jobs"

    metadata = {
        "cost_per_call": 0.0,
        "avg_latency_ms": 50,
        "requires_auth": False,
        "cacheable": False
    }

    def __init__(self, queue_service: QueueService):
        self.queue = queue_service

    async def run(self, action: str, job_type: str = None,
                  job_data: Dict = None, job_id: str = None, **kwargs) -> Dict:
        """
        Execute queue operations.

        @param action: Action to perform (submit/status/cancel)
        @param job_type: Type of job for submit action
        @param job_data: Job payload for submit action
        @param job_id: Job ID for status/cancel actions
        """
        if action == "submit":
            job = await self.queue.submit_job(
                job_type=JobType[job_type.upper()],
                payload=job_data,
                priority=kwargs.get("priority", "NORMAL")
            )
            return {
                "success": True,
                "job_id": job.id,
                "status": job.status.value,
                "metadata": {"tool": self.name}
            }

        elif action == "status":
            status = await self.queue.get_job_status(job_id)
            return {
                "success": True,
                "job_id": job_id,
                "status": status.value if status else "NOT_FOUND",
                "metadata": {"tool": self.name}
            }

        elif action == "cancel":
            cancelled = await self.queue.cancel_job(job_id)
            return {
                "success": cancelled,
                "job_id": job_id,
                "metadata": {"tool": self.name}
            }

        return {
            "success": False,
            "error": f"Unknown action: {action}",
            "metadata": {"tool": self.name}
        }
```

Create `de_onderbuik_v4/core/orchestration/tools/organizer_tool.py`:

```python
"""
Organizer Tool - Event Ingestion and Management

Wraps ingestion pipeline for event organizers.
"""

from typing import Dict, Any, Optional
from datetime import datetime
from core.ingestion.semantic_ingestion import SemanticIngestionPipeline
from core.extraction.unified import UnifiedExtractor
from core.queue.queue_service import QueueService

class OrganizerTool:
    """Event organizer tool for ingestion."""

    name = "organizer"
    description = "Submit and manage event information"

    metadata = {
        "cost_per_call": 0.001,  # Extraction cost
        "avg_latency_ms": 1000,
        "requires_auth": True,
        "cacheable": False
    }

    def __init__(self, ingestion_pipeline: SemanticIngestionPipeline,
                 unified_extractor: UnifiedExtractor,
                 queue_service: QueueService):
        self.ingestion = ingestion_pipeline
        self.extractor = unified_extractor
        self.queue = queue_service

    async def run(self, action: str, content: str = None,
                  content_type: str = "text", **kwargs) -> Dict:
        """
        Execute organizer operations.

        @param action: Action to perform (ingest/preview/status)
        @param content: Content to ingest (text or image base64)
        @param content_type: Type of content (text/image)
        """
        if action == "ingest":
            # Extract structured data
            if content_type == "text":
                extracted = await self.extractor.extract_from_text(content)
            else:  # image
                extracted = await self.extractor.extract_from_image(content)

            # Ingest into database
            event = await self.ingestion.ingest_event(extracted)

            # Queue for enrichment
            job = await self.queue.submit_enrichment(
                entity_id=event.id,
                entity_type="event",
                entity_data=event.dict()
            )

            return {
                "success": True,
                "event_id": event.id,
                "enrichment_job_id": job.id,
                "extracted_data": extracted.dict(),
                "metadata": {"tool": self.name}
            }

        elif action == "preview":
            # Just extract without ingesting
            if content_type == "text":
                extracted = await self.extractor.extract_from_text(content)
            else:
                extracted = await self.extractor.extract_from_image(content)

            return {
                "success": True,
                "preview": extracted.dict(),
                "metadata": {"tool": self.name}
            }

        return {
            "success": False,
            "error": f"Unknown action: {action}",
            "metadata": {"tool": self.name}
        }
```

### Step 5: Main Orchestrator with mem0 and Checkpointing

Create `de_onderbuik_v4/core/orchestration/conversation_orchestrator.py`:

```python
"""
Conversation Orchestrator - LangGraph with mem0 Memory Layer

Purpose:
    Central orchestrator using mem0 for ALL memory operations.
    Dramatically simplified compared to distributed memory management.

Critical Components:
    - ConversationOrchestrator: Main with mem0
    - mem0: Handles ALL memory operations
    - Checkpointer: Graph state persistence
    - Streaming: Real-time event streaming

Navigation Guide:
    1. Start with __init__ that sets up mem0
    2. See simplified node implementations
    3. Check how mem0 replaces multiple managers
    4. Review the dramatic code reduction

Design Decisions:
    - mem0 handles ALL memory operations
    - No custom memory managers needed
    - SQLite for graph checkpointing only
    - mem0 handles conversation persistence

Dependencies:
    - Used by: api/main_app.py
    - Depends on: mem0, langgraph.checkpoint
    - External: mem0 API (or self-hosted)

Major Simplifications:
    - No ConversationManager needed (mem0)
    - No ContextBuilder needed (mem0.search)
    - No ProfileManager needed (mem0)
    - No SessionManager needed (mem0 run_id)
    - No MemorySynthesizer (mem0 infer=True)
    - No HistorySearcher (mem0.search)
    - No PreferenceLearner (mem0 automatic)
"""
```

**Dramatically Simplified Orchestrator with mem0**:

```python
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.checkpoint.memory import MemorySaver
from typing import AsyncIterator, Optional, Dict, Any
from mem0 import Memory
import os

# Minimal imports - mem0 replaces most components
from core.response.orchestrator import ResponseOrchestrator
# NO TRANSLATION IMPORTS NEEDED - LLMs handle multilingual natively!

class ConversationOrchestrator:
    """Simplified orchestrator with mem0 handling all memory."""

    def __init__(self,
                 db_manager,
                 llm_service=None,
                 enable_persistence=True,
                 checkpoint_db="conversations.db"):
        """
        Initialize with mem0 replacing most components.

        Args:
            db_manager: ChromaDB manager (for non-memory operations)
            llm_service: Optional LLM service
            enable_persistence: Enable graph checkpointing
            checkpoint_db: SQLite database for graph state
        """
        self.db_manager = db_manager

        # Initialize mem0 - replaces ALL memory managers
        if os.getenv('MEM0_USE_LOCAL'):
            # Self-hosted configuration
            from mem0 import Memory
            config = {
                "vector_store": {
                    "provider": "chromadb",
                    "config": {
                        "collection_name": "mem0_memories",
                        "client": db_manager.client  # Reuse ChromaDB
                    }
                },
                "graph_store": {
                    "provider": "neo4j",
                    "config": {
                        "uri": os.getenv('NEO4J_URI'),
                        "username": os.getenv('NEO4J_USERNAME'),
                        "password": os.getenv('NEO4J_PASSWORD')
                    }
                } if os.getenv('NEO4J_URI') else None
            }
            self.mem0 = Memory(config)
        else:
            # Cloud API
            from mem0 import MemoryClient
            self.mem0 = MemoryClient(api_key=os.getenv('MEM0_API_KEY'))

        # Only keep essential services
        self.response_orchestrator = ResponseOrchestrator(llm_service)  # Response generation
        # NO TRANSLATOR NEEDED - LLM handles all languages natively!

        # Configure graph checkpointing (not memory persistence)
        if enable_persistence:
            self.checkpointer = SqliteSaver.from_conn_string(checkpoint_db)
        else:
            self.checkpointer = MemorySaver()

        # Keep only essential non-memory components
        from core.extraction.unified import UnifiedExtractor
        from core.queue.queue_service import QueueService
        from core.enrichment.pipeline_orchestrator import EnrichmentOrchestrator
        from core.services.service_registry import ServiceRegistry
        from core.ingestion.semantic_ingestion import SemanticIngestionPipeline
        from core.classification.pattern_classifier import get_pattern_classifier

        # Services that still handle non-memory operations
        self.unified_extractor = UnifiedExtractor()
        self.ingestion_pipeline = SemanticIngestionPipeline(db_manager)
        self.queue_service = QueueService(db_manager)
        self.service_registry = ServiceRegistry.get_instance()
        self.enrichment_orchestrator = EnrichmentOrchestrator(
            cache=db_manager.get_collection('enrichment_cache'),
            chromadb=db_manager
        )

        # Initialize simplified components
        self.tool_registry = self._create_tool_registry()
        self.core_agent = CoreAgent(
            pattern_classifier=get_pattern_classifier(),
            mem0_client=self.mem0,  # mem0 replaces all memory managers
            llm_client=llm_service
        )
        self.tool_executor = ToolExecutor(self.tool_registry)

        # Create graph
        self.graph = self._create_graph()

    def _create_tool_registry(self):
        """Create and populate tool registry with all available tools."""
        from core.orchestration.tools import (
            DiscoveryTool, EnrichmentTool, QueueTool,
            OrganizerTool, ProfileTool
        )

        registry = ToolRegistry()

        # Discovery tool for event search
        discovery_tool = DiscoveryTool(
            search_engine=UnifiedSearchEngine(self.db_manager),
            result_ranker=ResultRanker(),
            cache_manager=self.db_manager.get_collection('response_cache')
        )
        registry.register(discovery_tool)

        # Enrichment tool for entity enrichment
        enrichment_tool = EnrichmentTool(
            enrichment_orchestrator=self.enrichment_orchestrator,
            service_registry=self.service_registry,
            cost_manager=self.cost_manager
        )
        registry.register(enrichment_tool)

        # Queue tool for async operations
        queue_tool = QueueTool(
            queue_service=self.queue_service,
            analytics_tracker=self.analytics_tracker
        )
        registry.register(queue_tool)

        # Organizer tool for event submission
        organizer_tool = OrganizerTool(
            ingestion_pipeline=self.ingestion_pipeline,
            unified_extractor=self.unified_extractor,
            queue_service=self.queue_service,
            preference_tracker=self.preference_tracker
        )
        registry.register(organizer_tool)

        # Profile tool for user management
        profile_tool = ProfileTool(
            profile_manager=self.profile_manager,
            preference_tracker=self.preference_tracker
        )
        registry.register(profile_tool)

        return registry

    def _create_graph(self) -> StateGraph:
        """
        Create simplified LangGraph with mem0 handling memory.

        Features:
        1. Separate input/output schemas for clean API
        2. Command objects for routing
        3. mem0 handles ALL memory operations
        4. Dramatically simplified node structure
        """
        # Create graph with distinct schemas
        graph = StateGraph(
            AppState,  # Simplified state
            input_schema=InputState,
            output_schema=OutputState
        )

        # Simplified node structure - mem0 handles context and language
        graph.add_node("analyze", self.core_agent.decide)  # mem0 provides context & language pref

        # Tool execution nodes
        graph.add_node("execute_tool", self.tool_executor.execute)
        graph.add_node("clarify", self._clarification_node)
        graph.add_node("respond_direct", self._direct_response_node)
        graph.add_node("handle_error", self._error_handler_node)

        # Response generation
        graph.add_node("generate_response", self._generate_response_node)
        graph.add_node("update_memory", self._update_memory_node)  # Simplified mem0 update

        # Ultra-simplified edges - no translation needed!
        graph.add_edge(START, "analyze")  # Direct to analyze - model handles any language

        # Command.goto handles routing from 'analyze'
        graph.add_edge("execute_tool", "generate_response")
        graph.add_edge("clarify", "generate_response")
        graph.add_edge("respond_direct", "update_memory")
        graph.add_edge("handle_error", "generate_response")

        # Response flow
        graph.add_edge("generate_response", "update_memory")
        graph.add_edge("update_memory", END)  # Direct to END - no translation needed!

        # Compile with checkpointing and interrupts
        return graph.compile(
            checkpointer=self.checkpointer,
            interrupt_before=["clarify"]  # Human-in-the-loop
        )

    # NO TRANSLATION NODES NEEDED!
    # Modern LLMs handle multilingual queries natively
    # mem0 stores language preference, LLM responds accordingly

    async def _update_memory_node(self, state: AppState) -> Dict[str, Any]:
        """
        Simplified memory update with mem0.

        mem0 automatically:
        - Extracts facts and preferences
        - Synthesizes memories
        - Learns from interactions
        - Maintains conversation history
        """
        # mem0 handles everything with a single add() call
        messages = [
            {"role": "user", "content": state['query']},
            {"role": "assistant", "content": state.get('response', '')}
        ]

        # Add with automatic extraction (infer=True by default)
        self.mem0.add(
            messages=messages,
            user_id=state.get('user_id'),
            run_id=state.get('session_id'),  # Session context
            agent_id=state.get('selected_tool'),  # Tool-specific memory
            metadata={
                'intent': state.get('detected_intent'),
                'entities': state.get('active_entities', []),
                'confidence': state.get('confidence_score')
            }
        )

        # mem0 handles synthesis, preference learning, etc. automatically!
        return {}

    async def _generate_response_node(self, state: AppState) -> Dict[str, Any]:
        """
        Generate response using ResponseOrchestrator with language preference.

        Uses existing response generation with:
        - Cost-optimized strategy selection (Template/Hybrid/LLM)
        - Template responses for 60% of queries ($0)
        - Hybrid for enhanced responses ($0.001)
        - Full LLM for complex queries ($0.005)
        - Response in user's preferred language
        """
        # Get user's language preference
        user_language = state.get('user_language', 'en')

        # Determine query complexity for response strategy
        query_type = "simple"  # Default
        if state.get('detected_intent') == IntentType.GREETING:
            query_type = "greeting"
        elif state.get('requires_clarification'):
            query_type = "complex"

        # Prepare context for response generation
        response_context = {
            'location': state.get('user_preferences', {}).get('city', 'your area'),
            'date': 'today',  # Would extract from query
            'venue': None,
            'events': state.get('tool_result', {}).get('results', []),
            'language_instruction': f"Respond in {user_language}"  # Tell LLM which language
        }

        # For LLM-based responses, include language in the prompt
        if query_type != "greeting":  # Greetings use templates
            # The ResponseOrchestrator should pass language_instruction to the LLM
            response_result = await self.response_orchestrator.generate(
                query_type=query_type,
                events=response_context['events'],
                context=response_context,
                correlation_id=state.get('correlation_id', ''),
                # Pass language preference to the orchestrator
                system_prompt_addon=f"Respond in {user_language}. " +
                                  f"User query was: {state.get('query')}"
            )
        else:
            # For templates, we'd need multilingual templates or use LLM
            response_result = await self.response_orchestrator.generate(
                query_type=query_type,
                events=response_context['events'],
                context=response_context,
                correlation_id=state.get('correlation_id', '')
            )

        return {
            'response': response_result.text,  # Response in user's language
            'response_metadata': {
                'strategy': response_result.strategy.value,
                'cost_usd': response_result.cost_usd,
                'processing_time_ms': response_result.processing_time_ms,
                'language': user_language
            }
        }


    async def invoke(self, initial_state: Dict) -> Dict:
        """
        Invoke without persistence (stateless).

        Use for one-off queries without conversation history.
        """
        if not initial_state.get('query'):
            raise ValueError("Query is required")

        if not initial_state.get('correlation_id'):
            initial_state['correlation_id'] = generate_correlation_id()

        return await self.graph.ainvoke(initial_state)

    async def invoke_with_history(self,
                                 initial_state: Dict,
                                 thread_id: str) -> Dict:
        """
        Invoke with conversation history (stateful).

        Thread ID enables:
        - Conversation continuity across sessions
        - State recovery after interruptions
        - Multi-turn context preservation

        Args:
            initial_state: Query and user info
            thread_id: Unique conversation thread identifier

        Returns:
            Response with full conversation context
        """
        config = {"configurable": {"thread_id": thread_id}}
        return await self.graph.ainvoke(initial_state, config)

    async def stream(self,
                    initial_state: Dict,
                    thread_id: Optional[str] = None) -> AsyncIterator[Dict]:
        """
        Stream results as nodes complete.

        Enables real-time UI updates showing:
        - Translation progress
        - Context building
        - Tool execution
        - Response generation

        Yields:
            Dict with node name and output
        """
        config = {"configurable": {"thread_id": thread_id}} if thread_id else None

        async for chunk in self.graph.astream(initial_state, config):
            # Each chunk is {node_name: node_output}
            yield chunk

    async def stream_events(self,
                          initial_state: Dict,
                          thread_id: Optional[str] = None) -> AsyncIterator[Dict]:
        """
        Stream fine-grained events from execution.

        Provides detailed visibility including:
        - Node start/end events
        - State updates
        - Tool calls
        - Errors and retries

        Yields:
            Structured event dictionaries
        """
        config = {"configurable": {"thread_id": thread_id}} if thread_id else None

        async for event in self.graph.astream_events(
            initial_state,
            config,
            version="v2"
        ):
            # Filter and format events
            if event["event"] in ["on_node_start", "on_node_end"]:
                yield {
                    "type": event["event"],
                    "node": event["name"],
                    "data": event.get("data", {}),
                    "timestamp": datetime.now().isoformat()
                }

    async def get_state(self, thread_id: str) -> Dict:
        """
        Get current state for a conversation thread.

        Useful for:
        - Resuming interrupted conversations
        - Debugging conversation flow
        - Implementing conversation UI
        """
        config = {"configurable": {"thread_id": thread_id}}
        return await self.graph.aget_state(config)

    async def update_state(self,
                          thread_id: str,
                          updates: Dict) -> None:
        """
        Update conversation state directly.

        Enables:
        - Correcting misclassifications
        - Injecting context
        - Manual interventions
        """
        config = {"configurable": {"thread_id": thread_id}}
        await self.graph.aupdate_state(config, updates)
```

### Step 6: API Integration with Streaming

Update `de_onderbuik_v4/api/main_app.py`:

```python
"""
API integration with streaming and persistence support.
"""

from fastapi import FastAPI, WebSocket
from fastapi.responses import StreamingResponse
from core.orchestration.conversation_orchestrator import ConversationOrchestrator

class UpdatedMainApp:
    def __init__(self):
        # Initialize with persistence enabled
        self.orchestrator = ConversationOrchestrator(
            db_manager=get_db_manager(),
            enable_persistence=True,
            checkpoint_db="conversations.db"
        )

    async def query_handler(self, request: QueryRequest) -> Response:
        """
        Stateless query handler for one-off requests.
        """
        result = await self.orchestrator.invoke({
            "query": request.query,
            "user_id": request.user_id,
            "language": request.language
        })

        return Response(
            response=result["response"],
            metadata=result["response_metadata"],
            session_id=result["session_id"]
        )

    async def conversation_handler(self,
                                  request: ConversationRequest) -> Response:
        """
        Stateful handler with conversation history.

        Uses thread_id for conversation continuity.
        """
        # Generate thread_id from user + session
        thread_id = f"{request.user_id}_{request.session_id}"

        result = await self.orchestrator.invoke_with_history(
            initial_state={
                "query": request.query,
                "user_id": request.user_id,
                "session_id": request.session_id
            },
            thread_id=thread_id
        )

        return Response(**result)

    async def stream_handler(self, request: StreamRequest):
        """
        Streaming endpoint for real-time updates.
        """
        async def generate():
            thread_id = f"{request.user_id}_{request.session_id}"

            async for chunk in self.orchestrator.stream(
                {"query": request.query, "user_id": request.user_id},
                thread_id=thread_id
            ):
                # Format as Server-Sent Events
                yield f"data: {json.dumps(chunk)}\n\n"

        return StreamingResponse(
            generate(),
            media_type="text/event-stream"
        )

    @app.websocket("/ws/conversation/{user_id}")
    async def websocket_handler(self, websocket: WebSocket, user_id: str):
        """
        WebSocket for bidirectional streaming.
        """
        await websocket.accept()
        thread_id = f"{user_id}_{generate_session_id()}"

        try:
            while True:
                # Receive query
                data = await websocket.receive_json()

                # Stream events back
                async for event in self.orchestrator.stream_events(
                    {"query": data["query"], "user_id": user_id},
                    thread_id=thread_id
                ):
                    await websocket.send_json(event)

        except Exception as e:
            await websocket.close()
```

## Modern LangGraph Patterns Summary

### Key Updates from Latest Best Practices:

1. **State Definition with Reducers**:

```python
# Use Annotated with reducers for automatic merging
messages: Annotated[List[AnyMessage], add_messages]
tool_calls: Annotated[List[Dict], operator.add]
```

2. **Command Pattern for Control Flow**:

```python
# Combine state updates with routing
return Command(
    update={"intent": intent, "confidence": score},
    goto="execute_tool"  # No conditional edges needed
)
```

3. **Send API for Map-Reduce**:

```python
# Parallel processing with automatic aggregation
return [Send("process_entity", {"entity": e}) for e in entities]
```

4. **Checkpointing for Persistence**:

```python
# Thread-based conversation continuity
graph.compile(checkpointer=SqliteSaver.from_conn_string("convos.db"))
```

5. **Distinct Input/Output Schemas**:

```python
# Clean API contracts
StateGraph(InternalState, input_schema=InputState, output_schema=OutputState)
```

6. **Retry Policies**:

```python
# Built-in resilience
RetryPolicy(max_attempts=3, retry_on=(ConnectionError,))
```

7. **Streaming Support**:

```python
# Real-time updates
async for chunk in graph.astream(state): yield chunk
```

8. **MessagesState for Chat**:

```python
# Built-in message handling
class ChatState(MessagesState):
    user_id: str  # Add custom fields
```

## Context and Memory Flow

### How Context Flows Through the System

The orchestrator leverages the existing conversation infrastructure to maintain rich context throughout the conversation:

```python
# Context Flow Through LangGraph Nodes
1. BUILD_CONTEXT Node:
   - SessionManager: Creates/retrieves session state
   - ConversationManager: Builds comprehensive context (user, session, history)
   - ContextBuilder: Assembles context with relevance scoring (2K-8K tokens)
   - ProfileManager: Adds user preferences and personalization
   - HistorySearcher: Finds similar past conversations
   - FlowController: Determines conversation flow type (linear, clarification, exploration)

2. ANALYZE Node (Core Agent):
   - Receives enriched AppState with full context
   - Uses context for intent classification
   - Considers user preferences in tool selection
   - Enriches parameters with entities and context

3. EXECUTE Node (Tool Executor):
   - Tools receive context-aware parameters
   - Access to user preferences for personalization
   - Entity awareness for better results

4. UPDATE_MEMORY Node:
   - ConversationManager: Persists conversation turn
   - PreferenceLearner: Learns from interaction
   - MemorySynthesizer: Extracts insights every 5 turns
   - Updates session state for next turn

5. RESPOND Node:
   - Formats response with personalization
   - Preserves context for client
   - Includes clarification questions if needed
```

### Memory Components Integration

```python
MEMORY_INTEGRATION = {
    # Short-term Memory (Session)
    'session_state': {
        'manager': 'SessionManager',
        'storage': 'ChromaDB sessions collection',
        'ttl': '30 minutes',
        'contains': ['current_topic', 'recent_turns', 'active_filters']
    },

    # Working Memory (Context)
    'conversation_context': {
        'builder': 'ContextBuilder',
        'window': 'Last 10 turns',
        'tokens': '2K-8K dynamic',
        'contains': ['recent_turns', 'entities', 'user_preferences']
    },

    # Long-term Memory (Conversations)
    'conversation_history': {
        'manager': 'ConversationManager',
        'storage': 'ChromaDB conversations collection',
        'search': 'HistorySearcher with semantic search',
        'contains': ['full_history', 'summaries', 'entities']
    },

    # Synthesized Memory (Insights)
    'memory_synthesis': {
        'synthesizer': 'MemorySynthesizer',
        'frequency': 'Every 5 turns',
        'extracts': ['key_facts', 'preferences', 'intents'],
        'storage': 'Enriches user profile and conversation'
    },

    # User Memory (Preferences)
    'user_profile': {
        'manager': 'ProfileManager',
        'learner': 'PreferenceLearner',
        'storage': 'ChromaDB users collection',
        'contains': ['preferences', 'history', 'learned_patterns']
    }
}
```

### Context Preservation Strategies

```python
# Strategy 1: State Enrichment at Entry
async def enrich_initial_state(raw_state: Dict) -> AppState:
    """
    Enriches raw API request with full context.

    Steps:
    1. Retrieve or create session
    2. Load user profile
    3. Build conversation context
    4. Add recent memories
    5. Include entity tracking
    """
    pass

# Strategy 2: Context Passing Between Nodes
class ContextPreservingNode:
    """
    Base class for nodes that preserve context.

    Ensures context flows through graph without loss.
    """
    def process(self, state: AppState) -> AppState:
        # Process while preserving context fields
        result = self.execute_logic(state)

        # Preserve essential context
        for field in ['conversation_context', 'user_preferences',
                     'active_entities', 'synthesized_memories']:
            if field in state and field not in result:
                result[field] = state[field]

        return result

# Strategy 3: Context-Aware Tool Parameters
def enrich_tool_params(base_params: Dict, context: Dict) -> Dict:
    """
    Enriches tool parameters with context.

    Adds:
    - User location preferences
    - Price range from profile
    - Active entities from conversation
    - Time context from recent turns
    """
    enriched = base_params.copy()

    if context.get('user_preferences'):
        enriched['user_city'] = context['user_preferences'].get('city')
        enriched['price_range'] = context['user_preferences'].get('price_range')

    if context.get('active_entities'):
        enriched['entities'] = context['active_entities']

    return enriched
```

## Configuration Requirements

### Default Configuration

The orchestrator uses sensible defaults built into the code:

```python
# Built-in orchestrator configuration
ORCHESTRATOR_CONFIG = {
    'routing': {
        'confidence_threshold': 0.6,  # Minimum confidence for tool selection
        'default_tool': 'discovery'  # Fallback tool
    },
    'execution': {
        'max_retries': 2,  # Retry failed tools
        'timeout_multiplier': 1.5,  # Timeout increase per retry
        'default_timeout': 30.0  # Default tool timeout in seconds
    },
    'caching': {
        'enabled': True,  # Cache tool results
        'ttl_seconds': 1800,  # Cache duration
        'max_size_mb': 100  # Maximum cache size
    }
}
```

## Integration Patterns

### Tool Selection Strategy

```python
TOOL_SELECTION_RULES = {
    'greeting': [
        'pattern_match',     # Check greeting patterns first
        'context_check',     # Check if continuation
        'fallback_greeting'  # Default greeting response
    ],

    'complex_query': [
        'pattern_classify',  # Pattern-based classification
        'llm_classify',      # LLM-based intent detection
        'context_routing',   # Use conversation context
        'default_discovery'  # Default to search
    ]
}
```

### Error Handling Chains

```python
ERROR_HANDLING_STRATEGIES = {
    'timeout': {
        'handler': 'retry_with_increased_timeout',
        'max_attempts': 2,
        'backoff_factor': 1.5,
        'fallback': 'return_cached_or_error'
    },
    'tool_not_found': {
        'handler': 'use_default_tool',
        'default': 'discovery',
        'log_level': 'WARNING',
        'notify_user': True
    },
    'execution_error': {
        'handler': 'retry_then_fallback',
        'retries': 1,
        'fallback': 'graceful_degradation',
        'preserve_context': True
    }
}
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/orchestration/test_conversation_orchestrator.py

Test Coverage Requirements:
- Core Agent Tests:
  - test_intent_classification_patterns
  - test_tool_selection_logic
  - test_parameter_extraction
  - test_confidence_scoring
  - test_fallback_behavior

- Tool Executor Tests:
  - test_tool_loading
  - test_execution_with_timeout
  - test_retry_logic
  - test_error_handling
  - test_result_formatting

- Orchestrator Tests:
  - test_graph_creation
  - test_state_transitions
  - test_end_to_end_flow
  - test_error_propagation
  - test_response_formatting

- Tool Wrapper Tests:
  - test_discovery_tool_search
  - test_organizer_tool_ingestion
  - test_entity_tool_enrichment
  - test_profile_tool_updates
  - test_tool_interface_consistency
```

### Integration Tests

```python
# tests/integration/test_langgraph_integration.py

Integration Test Scenarios:
- test_complete_conversation_flow    # Full happy path with all nodes
- test_multi_turn_conversation       # Context preservation across turns
- test_tool_fallback_chains         # Error handling and fallbacks
- test_parallel_conversations       # Multiple concurrent orchestrations
- test_state_persistence            # State management across restarts
- test_backward_compatibility       # Existing API compatibility
```

### Performance Tests

```python
# tests/performance/test_orchestrator_performance.py

Performance Benchmarks:
- test_simple_query_latency         # Must complete in <100ms
- test_complex_query_latency        # Must complete in <500ms
- test_concurrent_orchestrations    # Must handle 100 concurrent requests
- test_memory_usage                 # Must stay under 50MB per orchestration
- test_graph_compilation_time       # Must compile in <1s
```

## Monitoring & Observability

### Key Metrics

```python
ORCHESTRATOR_METRICS = {
    # Availability Metrics
    'orchestrator_health': 'Binary health status of orchestrator',
    'graph_compilation_success': 'Successful graph compilations',
    'node_availability': 'Individual node health status',

    # Performance Metrics
    'orchestration_duration_ms': 'Total orchestration time',
    'node_execution_time_ms': 'Time per node execution',
    'tool_execution_time_ms': 'Time per tool execution',
    'state_transition_time_ms': 'Time for state transitions',

    # Business Metrics
    'intent_classification_accuracy': 'Correct intent detection rate',
    'tool_selection_accuracy': 'Correct tool selection rate',
    'conversation_success_rate': 'Successful conversation completion',

    # Quality Metrics
    'fallback_usage_rate': 'Frequency of fallback usage',
    'retry_rate': 'Tool execution retry frequency',
    'error_rate': 'Orchestration error frequency'
}
```

### Alert Thresholds

```python
ALERT_RULES = {
    'orchestration_latency_warning': 500,   # Warn if >500ms
    'orchestration_latency_critical': 2000, # Page if >2s
    'error_rate_warning': 0.05,            # Warn if >5% errors
    'error_rate_critical': 0.10,           # Page if >10% errors
    'memory_usage_warning': 100,           # Warn if >100MB
    'memory_usage_critical': 500           # Page if >500MB
}
```

### Logging Strategy

```python
# Structured logging examples
logger.info(
    "Orchestration started",
    extra={
        "orchestration_id": orchestration_id,
        "user_id": user_id,
        "query_length": len(query),
        "has_context": bool(context),
        "correlation_id": correlation_id
    }
)

logger.error(
    "Tool execution failed",
    extra={
        "orchestration_id": orchestration_id,
        "tool": tool_name,
        "error_type": type(e).__name__,
        "error_message": str(e),
        "retry_count": retry_count,
        "will_retry": retry_count < max_retries
    }
)
```

## Performance Optimization

### Optimization Strategies

```python
# Strategy 1: Graph Compilation Caching
GRAPH_CACHE_CONFIG = {
    'cache_compiled_graph': True,
    'recompile_on_change': False,
    'warmup_on_startup': True
}

# Strategy 2: Tool Result Caching
async def cached_tool_execution(tool, params, cache_key):
    """
    Execute tool with caching for repeated queries.

    Benefits:
    - Reduced API calls to external services
    - Faster response for common queries
    - Lower operational costs
    """
    cached = await cache.get(cache_key)
    if cached:
        return cached

    result = await tool.run(**params)
    await cache.set(cache_key, result, ttl=1800)
    return result

# Strategy 3: Parallel Node Execution (future)
async def parallel_node_execution(nodes, state):
    """
    Execute independent nodes in parallel.

    Concurrency limit: 3 (prevent resource exhaustion)
    """
    # Future enhancement for parallel tool execution
    pass
```

### Resource Management

```python
# Connection pooling for tools
TOOL_CONNECTION_CONFIG = {
    'min_connections': 2,    # Minimum pool size per tool
    'max_connections': 10,   # Maximum pool size per tool
    'connection_timeout': 5, # Connection timeout seconds
    'idle_timeout': 300     # Close idle connections after 5 min
}

# Memory management
MEMORY_LIMITS = {
    'state_size_max': '10MB',      # Maximum state object size
    'cache_size_max': '100MB',     # Tool result cache size
    'graph_memory_max': '50MB'     # Graph execution memory
}
```

## Success Criteria

**Implementation Checklist (Updated with Latest Patterns):**

**Core LangGraph Patterns:**

- [ ] State defined with Annotated fields and reducers
- [ ] MessagesState extended for chat applications
- [ ] Distinct Input/Output schemas implemented
- [ ] Command pattern used for control flow (no conditional edges)
- [ ] Send API integrated for map-reduce patterns

**Persistence & Resilience:**

- [ ] SQLite checkpointing configured for persistence
- [ ] Thread IDs used for conversation continuity
- [ ] Retry policies configured for network errors
- [ ] Interrupt points added for human-in-the-loop
- [ ] State recovery after interruptions working

**Streaming & Real-time:**

- [ ] astream() method for node-level streaming
- [ ] astream_events() for fine-grained events
- [ ] WebSocket handler for bidirectional streaming
- [ ] Server-Sent Events endpoint for unidirectional streaming

**Tool Integration:**

- [ ] All tool wrappers created with modern patterns:
  - [ ] DiscoveryTool (search and ranking)
  - [ ] EnrichmentTool (with parallel Send API)
  - [ ] QueueTool (async job management)
  - [ ] OrganizerTool (event ingestion)
  - [ ] ProfileTool (user management)
- [ ] Core Agent returns Command objects
- [ ] Tool Executor uses retry policies
- [ ] Parallel enrichment with Send API working

**API & Compatibility:**

- [ ] API integration with streaming support
- [ ] Stateful and stateless endpoints
- [ ] All existing endpoints maintain compatibility
- [ ] WebSocket support for real-time conversations

**Testing Checklist:**

- [ ] Unit test coverage >90% for new components
- [ ] Integration tests for complete flows passing
- [ ] Performance benchmarks met (<200ms for simple queries)
- [ ] Multi-turn conversation tests passing
- [ ] Error handling and fallback tests passing
- [ ] Backward compatibility tests passing
- [ ] Context preservation tests passing
- [ ] Memory synthesis tests working
- [ ] Preference learning integration verified

**Documentation Checklist:**

- [ ] All files have complete documentation headers
- [ ] Design decisions documented in code
- [ ] Migration guide created for operations team
- [ ] Tool wrapper interfaces documented
- [ ] State transition diagram updated
- [ ] Monitoring dashboard configured
- [ ] Context flow diagram documented
- [ ] Memory integration patterns documented

**Integration Checklist (Context & Memory):**

- [ ] Integrated with ConversationManager for turn processing
- [ ] Connected to ContextBuilder for rich context assembly
- [ ] ProfileManager integration for user preferences
- [ ] SessionManager for session state preservation
- [ ] MemorySynthesizer for insight extraction
- [ ] FlowController for natural conversation flow
- [ ] HistorySearcher for similar conversation retrieval
- [ ] PreferenceLearner for implicit learning
- [ ] Entity tracking across conversation turns
- [ ] ChromaDB collections properly accessed

**Integration Checklist (Core Services):**

- [ ] Integrated with existing pattern classifier
- [ ] Connected to all existing services via tools
- [ ] Session management preserved across turns
- [ ] Conversation history maintained and searchable
- [ ] Caching strategy integrated with context
- [ ] Observability metrics exposed with context data

## Notes

**Implementation Guidance:**

- Start with Core Agent and Tool Executor as they're the foundation
- Implement one tool wrapper at a time, starting with Discovery
- Keep the graph simple initially - avoid complex branching
- Test each node independently before integration
- Ensure backward compatibility with existing API contracts

**Performance Considerations:**

- Graph compilation happens once at startup (negligible overhead)
- State updates are in-memory (very fast)
- Tool execution time dominates total latency
- Caching is critical for sub-200ms responses
- Consider async tool execution for independent operations

**Future Enhancements:**

- Parallel tool execution for independent operations
- Dynamic tool registration at runtime
- LLM-powered routing for complex queries
- Graph visualization for debugging
- State persistence for long-running conversations

---

## Module Integration Details

### Language Handling with LLMs

The orchestrator leverages modern LLM capabilities for multilingual support:

**How It Works:**

- **No Translation Layer Needed**: Modern LLMs like Gemini 2.5 Flash understand and respond in 100+ languages
- **mem0 Stores Preference**: User's language preference stored as any other preference
- **Single API**: Just OpenRouter/Gemini, no separate translation APIs

**Integration Points:**

1. **Language Detection**:

   - mem0 automatically extracts language preferences from conversations
   - Examples: "I prefer Dutch", "Speak to me in French"
   - Stored as user preference alongside other preferences

2. **Query Processing**:

   - LLM processes queries in ANY language directly
   - No translation step needed
   - Better context understanding than translation + processing

3. **Response Generation**:
   - Pass language preference to LLM: "Respond in {user_language}"
   - LLM generates response directly in target language
   - More natural and contextual than post-translation

**Benefits:**

- **600+ lines of code eliminated** (translation modules)
- **No translation API costs** or latency
- **Better quality** - LLMs understand nuance better than translation APIs
- **Simpler architecture** - one less service to manage

### Session Module Integration

The orchestrator leverages SessionManager for stateful conversations:

**Components Used:**

- **SessionManager**: High-level session orchestration
- **SessionsCollection**: ChromaDB-backed session storage
- **30-minute TTL**: Automatic session cleanup

**Integration Points:**

1. **Session Creation/Retrieval**:

   - `create_or_get_session()` handles both new and existing sessions
   - Loads user preferences automatically from UsersCollection
   - Extends TTL on access to keep active sessions alive

2. **Context Building**:

   - `get_full_context()` provides comprehensive session context
   - Includes conversation history, user preferences, similar conversations
   - Preserves session state across conversation turns

3. **Turn Management**:
   - `add_turn()` persists each conversation turn
   - Updates user activity and search history
   - Maintains conversation flow across requests

**Benefits:**

- Automatic session management with TTL
- User preferences loaded automatically
- Conversation continuity across multiple turns
- Integration with user profiles for personalization

### Response Module Integration

The orchestrator uses ResponseOrchestrator for cost-optimized generation:

**Components Used:**

- **ResponseOrchestrator**: Strategy selection based on complexity
- **TemplateResponseGenerator**: Zero-cost template responses
- **Response Strategies**: TEMPLATE ($0), HYBRID ($0.001), FULL_LLM ($0.005)

**Integration Points:**

1. **Strategy Selection**:
   - Greetings → Template strategy
   - Simple queries → Template if possible
   - Complex/clarification → LLM strategy
2. **Context Preparation**:

   - User preferences (location, price range)
   - Tool results (events, venues)
   - Conversation context for relevance

3. **Response Generation**:
   - Always generates in English first
   - Cost tracking for each response
   - Fallback to templates on LLM failure

**Benefits:**

- 60% of queries handled with zero-cost templates
- Automatic cost optimization
- Graceful degradation on service failures
- Consistent response quality

## Context and Memory Integration Summary

The LangGraph orchestrator fully leverages the existing conversation infrastructure to provide rich, context-aware conversations:

**Context Components Used:**

- **ContextBuilder**: Assembles 2K-8K tokens of relevant context with dynamic sizing
- **ConversationManager**: Maintains conversation state and history across turns
- **ProfileManager**: Provides user preferences and personalization data
- **SessionManager**: Preserves session state with 30-minute TTL
- **FlowController**: Determines conversation flow type (linear, clarification, exploration)

**Memory Systems Integrated:**

- **Short-term**: Session state in ChromaDB with automatic cleanup
- **Working**: Last 10 conversation turns with entity tracking
- **Long-term**: Full conversation history with semantic search
- **Synthesized**: Insights extracted every 5 turns via MemorySynthesizer
- **User**: Preferences learned implicitly via PreferenceLearner

**Key Benefits of Integration:**

- Tools receive context-enriched parameters for better results
- Intent classification uses conversation history and user preferences
- Natural conversation flow with clarifications and topic tracking
- Personalized responses based on learned preferences
- Similar past conversations inform current responses
- Entity continuity maintained across conversation turns

---

## What Gets Replaced vs. What Gets Leveraged

### Components Being REPLACED:

1. **Distributed Main Agent Logic** → Centralized LangGraph orchestrator
2. **Hidden orchestration** across multiple files → Single observable state machine
3. **Unclear flow control** → Explicit state transitions in graph
4. **Ad-hoc context passing** → Structured AppState flowing through nodes

### Components Being LEVERAGED (Not Replaced):

1. **Translation Module** - Full integration for multilingual support
2. **SessionManager** - Used for session creation and management
3. **ConversationManager** - Used for conversation history and context
4. **ContextBuilder** - Used for intelligent context assembly
5. **ProfileManager** - Used for user preferences and personalization
6. **ResponseOrchestrator** - Used for cost-optimized response generation
7. **MemorySynthesizer** - Used for extracting conversation insights
8. **FlowController** - Used for natural conversation flow
9. **HistorySearcher** - Used for finding similar conversations
10. **PreferenceLearner** - Used for implicit preference learning
11. **UnifiedExtractor** - Used for structured data extraction from queries
12. **QueueService** - Used for async job management and background processing
13. **EnrichmentOrchestrator** - Used for parallel entity enrichment
14. **ServiceRegistry** - Used for managing external API providers
15. **CostManager** - Used for tracking and controlling API costs
16. **AnalyticsTracker** - Used for monitoring and performance tracking
17. **PreferenceTracker** - Used for tracking user interactions
18. **SearchAnalytics** - Used for search performance monitoring
19. **SemanticIngestionPipeline** - Used for event ingestion processing
20. **All ChromaDB Collections** - Continue to be used as-is
21. **All existing APIs** - Maintain backward compatibility

## Code to Delete When Using mem0

The following components can be completely removed when using mem0 as they're no longer needed:

### Translation Components (DELETE):

```python
# Translation Layer - REPLACED BY LLM NATIVE MULTILINGUAL
core/translation/resilient_translator.py         # 480 lines - LLMs handle this natively
core/translation/translation_shim.py            # 145 lines - Not needed
core/translation/__init__.py                    # Module can be deleted
# Total: 625+ lines of translation code eliminated
```

### Memory Management Components (DELETE):

```python
# Session & Conversation Management (Recipe 008) - REPLACED BY mem0
core/collections/sessions_collection.py          # mem0 handles sessions via run_id
core/collections/conversations_collection.py     # mem0 stores conversations
core/session/session_manager.py                  # mem0 manages session state

# Conversation History (Recipe 013) - REPLACED BY mem0
core/conversation/conversation_manager.py        # mem0 handles stateful conversations
core/conversation/context_builder.py            # mem0.search() provides context
core/conversation/memory_synthesis.py           # mem0 automatic extraction (infer=True)
core/conversation/history_search.py             # mem0.search() replaces this
core/conversation/flow_controller.py            # Keep if flow logic still needed

# Preference Learning (Recipe 014) - REPLACED BY mem0
core/learning/preference_learner.py             # mem0 learns automatically
core/learning/implicit_learner.py               # mem0 infers from behavior
core/learning/explicit_learner.py               # mem0 extracts from statements
core/learning/preference_analytics.py           # mem0 provides analytics

# User Profiles (Recipe 012) - REPLACED BY mem0
core/profile/profile_manager.py                 # mem0 handles user memory
core/profile/preference_tracker.py              # mem0 tracks automatically
core/collections/users_collection.py            # mem0 stores user data

# API Routes (Can be simplified or removed)
api/routes/profile.py                           # Simplified to mem0 operations
api/routes/conversation.py                      # Simplified to mem0 operations
api/middleware/session.py                       # Simplified - mem0 handles sessions

# Test Files (No longer needed)
tests/unit/session/                             # All session tests
tests/unit/conversation/                        # All conversation tests
tests/unit/learning/                            # All learning tests
tests/unit/profile/                             # All profile tests
tests/integration/test_preference_learning_flow.py
```

### Collections to Remove from ChromaDB:

```python
# These ChromaDB collections are no longer needed:
- sessions        # mem0 handles with run_id
- conversations   # mem0 stores all conversations
- users          # mem0 stores user data
```

### Simplified Components (KEEP but simplify):

```python
# Keep these but dramatically simplify:
core/response/orchestrator.py      # Still needed for response generation
core/extraction/unified.py         # Still needed for parameter extraction (handles any language)
core/queue/                        # Still needed for async jobs
core/enrichment/                   # Still needed for API enrichment
core/search/                       # Still needed for event search (not memory)
core/collections/events_collection.py    # Still needed for event data
core/collections/organizers_collection.py # Still needed for organizer data
core/collections/cache_collection.py     # Still needed for API response caching
```

## Migration Benefits Summary

### Before (Distributed Memory Management + Translation):

- **10+ memory managers** across different components
- **1500+ lines** of memory management code
- **625+ lines** of translation infrastructure
- **Complex context building** with multiple steps
- **Manual memory synthesis** every N turns
- **Separate preference learning** logic
- **Multiple ChromaDB collections** for memory
- **Separate translation API** integration

### After (mem0 + LLM Native Multilingual):

- **1 mem0 client** for ALL memory operations
- **~100 lines** of mem0 integration code
- **0 lines** of translation code (LLM handles natively)
- **Single API call** for context retrieval
- **Automatic memory synthesis** with infer=True
- **Built-in preference learning** including language
- **Optional graph memory** for relationships
- **Single LLM API** for everything (no translation API)

### Code Reduction:

- **~45% less code** overall (up from 40%)
- **90% reduction** in memory management code
- **100% reduction** in translation code
- **Eliminated 8+ separate managers** (including translator)
- **Simplified from 25+ files to 3-4 files**

### Performance Benefits:

- **Faster context retrieval** with optimized search
- **Automatic deduplication** reduces redundancy
- **Built-in caching** for repeated queries
- **Graph relationships** for richer context

---

**Recipe Metadata:**

- **Complexity**: Medium (simplified from High)
- **Estimated Implementation Time**: 1-2 days (reduced from 3-5)
- **Dependencies**: mem0, LangGraph, existing tools
- **Impact**: MAJOR simplification and improvement
- **Priority**: P1 (High - dramatic code reduction)
- **Breaking Changes**: None externally - internal architecture change
- **Migration**: No migration needed (prototype phase)

**Key Simplifications with mem0 + LLM:**

- Single memory API replaces 10+ managers
- No translation layer needed - LLMs are multilingual
- Automatic memory extraction and synthesis
- Built-in preference learning (including language)
- Graph memory for entity relationships
- Unified search across all memory types
- Automatic deduplication and updates
- No custom memory persistence logic needed
- 625+ lines of translation code eliminated
- Single API (OpenRouter) for all language processing

---

_Recipe Version: 6.0 (Simplified with mem0 + LLM Native Multilingual)_  
_Last Updated: September 14, 2025_  
_Next Review: After mem0 implementation_  
_Status: Updated to use mem0 for memory + LLM for multilingual (no translation layer)_
