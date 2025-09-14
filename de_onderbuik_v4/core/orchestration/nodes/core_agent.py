"""
Core Agent - Decision Node with mem0 Memory Context

Purpose:
    Analyzes queries using mem0 context and routes with simplified control flow.
    All memory operations delegated to mem0 for dramatic simplification.

Critical Components:
    - CoreAgent: Main decision class using mem0
    - mem0 client: Retrieves relevant memories
    - IntentClassifier: Determines user intent
    - Context building from mem0 memories

Navigation Guide:
    1. Start with decide() that queries mem0
    2. See _get_mem0_context() for context retrieval
    3. Check _classify_intent() for intent detection
    4. Review _prepare_tool_execution() for tool routing

Design Decisions:
    - mem0 handles ALL memory operations
    - No custom context building needed
    - Pattern classifier for intent detection
    - Simplified routing logic (no complex Command objects in v0.0.20)

Dependencies:
    - Used by: ConversationOrchestrator
    - Depends on: mem0, pattern classifier, unified extractor
    - External: mem0 API (or self-hosted)

Example Usage:
    agent = CoreAgent(classifier, mem0_client)
    next_node, updates = await agent.decide(state)
    # Returns next node and state updates

Performance Notes:
    - mem0 context retrieval: 10-50ms
    - Intent classification: 5-20ms
    - Total decision time: <100ms
"""

from typing import Literal, Tuple, Dict, Any, Optional, List
from datetime import datetime
import logging

# Required mem0 components
from mem0 import Memory, MemoryClient

from ..state import AppState, IntentType
from ...contracts.orchestration import DecisionAgent, DecisionResult, AgentMetadata, AgentType
from ...observability.structured_logger import get_logger


class CoreAgent(DecisionAgent):
    """Core decision agent using mem0 for all memory operations."""

    # Agent metadata following contract
    metadata = AgentMetadata(
        agent_type=AgentType.DECISION,
        avg_latency_ms=50,
        supports_streaming=False,
        supports_parallel=False,
        requires_memory=True,
        confidence_threshold=0.6,
        dependencies=["mem0", "pattern_classifier"]
    )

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

    def __init__(self, pattern_classifier, mem0_client=None, llm_client=None):
        """
        Initialize with mem0 replacing all memory components.

        @param pattern_classifier: For intent classification
        @type pattern_classifier: PatternClassifier
        @param mem0_client: Unified memory management
        @type mem0_client: Optional[Memory or MemoryClient]
        @param llm_client: Optional LLM for complex queries
        @type llm_client: Optional[Any]
        """
        self.classifier = pattern_classifier
        self.mem0 = mem0_client
        self.llm_client = llm_client
        self.logger = get_logger(__name__)

        # Warn if mem0 client not provided
        if not mem0_client:
            self.logger.warning("mem0 client not provided - running without memory")

    async def decide(self, state: Dict[str, Any]) -> DecisionResult:
        """
        Make routing decision using mem0 for context.

        mem0 automatically provides:
        - User preferences and history
        - Session context
        - Entity relationships
        - Past similar conversations

        @param state: Current conversation state
        @type state: Dict[str, Any]
        @return: Decision result with next node and updates
        @rtype: DecisionResult
        """
        try:
            # Get context from mem0 (replaces all context building)
            context = await self._get_mem0_context(state)

            # Classify intent with confidence
            intent, confidence = await self._classify_intent(
                state['query'],
                context
            )

            # Update state with context information
            state_updates = {
                "detected_intent": intent,
                "confidence_score": confidence,
                "user_language": context.get("user_language", "en"),
                "user_preferences": context.get("preferences", {})
            }

            # Low confidence - need clarification
            if confidence < self.CLARIFICATION_THRESHOLD:
                self.logger.info(
                    f"Low confidence ({confidence:.2f}) for query",
                    extra={"query": state['query'][:50], "intent": intent.value}
                )
                state_updates["response"] = "I need clarification on your request."
                return DecisionResult(
                    next_node="clarify",
                    state_updates=state_updates,
                    confidence=confidence,
                    reasoning="Low confidence requires clarification"
                )

            # High confidence greeting - direct response
            if intent == IntentType.GREETING and confidence > self.HIGH_CONFIDENCE_THRESHOLD:
                greeting = self._generate_personalized_greeting(context)
                state_updates["response"] = greeting
                return DecisionResult(
                    next_node="respond_direct",
                    state_updates=state_updates,
                    confidence=confidence,
                    reasoning="High confidence greeting"
                )

            # Normal tool execution flow
            tool_name, params = await self._prepare_tool_execution(
                intent, state, context
            )

            state_updates.update({
                "selected_tool": tool_name,
                "tool_params": params,
                "tool_calls": [{"tool": tool_name, "params": params}]
            })

            return DecisionResult(
                next_node="execute_tool",
                state_updates=state_updates,
                confidence=confidence,
                reasoning=f"Routing to {tool_name} for {intent.value}"
            )

        except Exception as e:
            self.logger.error(
                f"Core agent decision failed: {e}",
                extra={"query": state.get('query', ''), "error": str(e)},
                exc_info=True
            )
            error_info = {
                "type": "classification_error",
                "message": str(e),
                "timestamp": datetime.now().isoformat()
            }
            return DecisionResult(
                next_node="handle_error",
                state_updates={
                    "errors": [error_info],
                    "fallback_used": True
                },
                confidence=0.0,
                reasoning=f"Exception occurred: {str(e)}"
            )

    async def _get_mem0_context(self, state: AppState) -> Dict[str, Any]:
        """
        Get context from mem0 - replaces all context building.

        mem0 automatically retrieves:
        - Relevant memories based on query
        - User preferences (including language)
        - Session context
        - Entity relationships

        @param state: Current conversation state
        @type state: AppState
        @return: Context dictionary with memories and preferences
        @rtype: Dict[str, Any]
        """
        if not self.mem0 or not state.get('user_id'):
            return {"user_language": "en", "has_history": False}

        try:
            # Single mem0 search gets ALL relevant context
            memories = self._search_mem0(
                query=state['query'],
                user_id=state['user_id'],
                run_id=state.get('session_id'),
                limit=20
            )

            # Extract preferences including language
            preferences = self._extract_preferences_from_memories(memories)
            entities = self._extract_entities_from_memories(memories)

            # Extract language preference specifically
            user_language = preferences.get('language', 'en')

            # Check for explicit language statements in recent memories
            for memory in memories.get('results', []):
                memory_text = memory.get('memory', '').lower()
                if 'language' in memory_text:
                    # Examples: "I prefer Dutch", "speak to me in French"
                    if 'dutch' in memory_text or 'nederlands' in memory_text:
                        user_language = 'nl'
                    elif 'french' in memory_text or 'français' in memory_text:
                        user_language = 'fr'
                    elif 'spanish' in memory_text or 'español' in memory_text:
                        user_language = 'es'
                    # Add more as needed

            self.logger.debug(
                f"Retrieved mem0 context",
                extra={
                    "user_id": state['user_id'],
                    "memory_count": len(memories.get('results', [])),
                    "language": user_language
                }
            )

            return {
                "memories": memories,
                "preferences": preferences,
                "entities": entities,
                "user_language": user_language,
                "has_history": len(memories.get('results', [])) > 0
            }

        except Exception as e:
            self.logger.warning(
                f"Failed to retrieve mem0 context: {e}",
                extra={"user_id": state.get('user_id')},
                exc_info=True
            )
            return {"user_language": "en", "has_history": False}

    def _search_mem0(self, query: str, user_id: str, 
                          run_id: Optional[str] = None, limit: int = 20) -> Dict:
        """
        Search mem0 with proper error handling.
        
        @param query: Search query
        @type query: str
        @param user_id: User identifier
        @type user_id: str
        @param run_id: Optional session/run identifier
        @type run_id: Optional[str]
        @param limit: Maximum number of results
        @type limit: int
        @return: Search results from mem0
        @rtype: Dict
        """
        try:
            # Adapt to mem0 API - check if it's sync or async
            if hasattr(self.mem0, 'search'):
                if run_id:
                    return self.mem0.search(
                        query=query,
                        user_id=user_id,
                        run_id=run_id,
                        limit=limit
                    )
                else:
                    return self.mem0.search(
                        query=query,
                        user_id=user_id,
                        limit=limit
                    )
            else:
                self.logger.warning("mem0 search method not available")
                return {"results": []}
                
        except Exception as e:
            self.logger.error(f"mem0 search failed: {e}", exc_info=True)
            return {"results": []}

    def _extract_preferences_from_memories(self, memories: Dict) -> Dict[str, Any]:
        """
        Extract user preferences from mem0 memories.
        
        @param memories: mem0 search results
        @type memories: Dict
        @return: Extracted preferences
        @rtype: Dict[str, Any]
        """
        preferences = {}
        for memory in memories.get('results', []):
            memory_text = memory.get('memory', '').lower()
            
            # Extract common preferences
            if 'prefer' in memory_text or 'like' in memory_text:
                # Simple preference extraction
                if 'jazz' in memory_text:
                    preferences.setdefault('music_genres', []).append('jazz')
                if 'rock' in memory_text:
                    preferences.setdefault('music_genres', []).append('rock')
                if 'classical' in memory_text:
                    preferences.setdefault('music_genres', []).append('classical')
                    
            # Extract location preferences
            if 'live in' in memory_text or 'from' in memory_text:
                # Simple location extraction
                for city in ['amsterdam', 'rotterdam', 'utrecht', 'den haag']:
                    if city in memory_text:
                        preferences['city'] = city
                        
        return preferences

    def _extract_entities_from_memories(self, memories: Dict) -> List[str]:
        """
        Extract active entities from mem0 memories.
        
        @param memories: mem0 search results
        @type memories: Dict
        @return: List of entity names
        @rtype: List[str]
        """
        entities = []
        for memory in memories.get('results', []):
            # mem0 graph memory tracks entity relationships
            if 'metadata' in memory and 'entities' in memory['metadata']:
                entities.extend(memory['metadata']['entities'])
        return list(set(entities))  # Unique entities

    async def _classify_intent(self, query: str, context: Dict) -> Tuple[IntentType, float]:
        """
        Classify intent with mem0 context.
        
        @param query: User query
        @type query: str
        @param context: Context from mem0
        @type context: Dict
        @return: Tuple of (intent, confidence)
        @rtype: Tuple[IntentType, float]
        """
        # Pattern-based classification first
        result = self.classifier.classify(query)

        # If low confidence and LLM available, use context
        if result.confidence < 0.7 and self.llm_client and context.get('memories'):
            # Enhanced classification with mem0 context
            llm_result = await self._llm_classify_with_context(query, context)
            if llm_result and llm_result.confidence > result.confidence:
                return llm_result.intent, llm_result.confidence

        return result.intent, result.confidence

    async def _llm_classify_with_context(self, query: str, context: Dict):
        """
        Use LLM for enhanced classification with context.
        
        @param query: User query
        @type query: str
        @param context: mem0 context
        @type context: Dict
        @return: Classification result or None
        """
        # Placeholder for LLM-enhanced classification
        # Would use context from mem0 to improve classification
        return None

    async def _prepare_tool_execution(self,
                                     intent: IntentType,
                                     state: AppState,
                                     context: Dict) -> Tuple[str, Dict]:
        """
        Prepare tool with mem0-enriched parameters.
        
        @param intent: Classified user intent
        @type intent: IntentType
        @param state: Current conversation state
        @type state: AppState
        @param context: Context from mem0
        @type context: Dict
        @return: Tuple of (tool_name, parameters)
        @rtype: Tuple[str, Dict]
        """
        tool_name, _ = self.TOOL_MAPPINGS.get(
            intent,
            ("discovery_tool", 0.5)
        )

        # Extract parameters from query - model handles any language
        query_params = await self._extract_query_parameters(state['query'])

        # Enrich with mem0 context including language
        params = query_params or {}
        params.update({
            'user_preferences': context.get('preferences', {}),
            'entities': context.get('entities', []),
            'has_history': context.get('has_history', False),
            'user_language': context.get('user_language', 'en'),
            'query': state['query']  # Original query in user's language
        })

        self.logger.info(
            f"Prepared tool execution",
            extra={
                "tool": tool_name,
                "intent": intent.value,
                "has_preferences": bool(params.get('user_preferences')),
                "language": params.get('user_language')
            }
        )

        return tool_name, params

    async def _extract_query_parameters(self, query: str) -> Optional[Dict]:
        """
        Extract structured parameters from query.
        
        @param query: User query text
        @type query: str
        @return: Extracted parameters or None
        @rtype: Optional[Dict]
        """
        # Use existing unified extractor if available
        try:
            from ...extraction.unified import UnifiedExtractor
            extractor = UnifiedExtractor()
            result = await extractor.extract_query(query)
            return result.model_dump() if result else {}
        except Exception as e:
            self.logger.warning(f"Query parameter extraction failed: {e}")
            return {}

    def _generate_personalized_greeting(self, context: Dict) -> str:
        """
        Generate greeting using mem0 context.
        
        @param context: Context from mem0
        @type context: Dict
        @return: Personalized greeting message
        @rtype: str
        """
        if context.get('has_history'):
            return "Welcome back! How can I help you today?"
        return "Hello! How can I assist you with events today?"

    def get_confidence_threshold(self) -> float:
        """
        Get the confidence threshold for this agent.
        
        @return: Minimum confidence for decisions
        @rtype: float
        """
        return self.CLARIFICATION_THRESHOLD

    def is_healthy(self) -> bool:
        """
        Check if the agent is healthy and ready to make decisions.
        
        @return: True if agent is operational
        @rtype: bool
        """
        # Agent is healthy if classifier is available
        return self.classifier is not None
