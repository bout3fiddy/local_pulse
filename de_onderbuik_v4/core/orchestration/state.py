"""
Conversation State - LangGraph State with mem0 Memory Layer

Purpose:
    Defines simplified conversation state with mem0 handling all memory operations.
    Dramatically reduces complexity by eliminating distributed memory management.

Critical Components:
    - AppState: Main state with Annotated fields and reducers
    - InputState: Schema for client input
    - OutputState: Schema for client output
    - IntentType: User intent classification enum
    - mem0 integration for memory operations

Navigation Guide:
    1. Start with AppState for conversation flow state
    2. See InputState/OutputState for API contracts
    3. mem0 handles all memory persistence and retrieval
    4. IntentType defines possible user intents

Design Decisions:
    - Simplified state - mem0 handles context and preferences
    - No custom memory fields - all in mem0
    - Annotated fields with reducers for automatic state merging
    - Separate Input/Output schemas for clean API contracts

Dependencies:
    - Used by: All orchestration components
    - Depends on: langgraph, mem0
    - External: mem0 API (or self-hosted instance)

Example Usage:
    state = AppState(
        user_id="user123",
        session_id="session456",
        query="Find jazz concerts tonight"
    )
    # mem0 handles all context and memory operations

Performance Notes:
    - State operations: <1ms (in-memory)
    - mem0 operations: 10-50ms (API calls)
    - No complex memory synthesis needed
"""

from typing import Annotated, Optional, List, Dict, Any
from typing_extensions import TypedDict
from enum import Enum
import operator
import uuid
from datetime import datetime

# Import LangGraph components
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage, BaseMessage


class IntentType(Enum):
    """Possible user intents for routing."""
    DISCOVERY = "discovery"
    ORGANIZER = "organizer"
    ENTITY_INFO = "entity_info"
    PROFILE_UPDATE = "profile_update"
    GREETING = "greeting"
    UNKNOWN = "unknown"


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

    # User preferences from mem0
    user_preferences: Optional[Dict[str, Any]]


# Alternative: Minimal chat state for simpler applications
class ChatState(TypedDict, total=False):
    """
    Minimal chat state - mem0 handles everything else.
    LLM handles multilingual natively.
    """
    user_id: Optional[str]
    session_id: Optional[str]  # Maps to mem0 run_id
    user_language: Optional[str]  # From mem0 preferences
    detected_intent: Optional[IntentType]
    tool_results: Annotated[List[Any], operator.add]
    
    # Messages handling
    messages: Annotated[List[AnyMessage], add_messages]


# Helper functions for state management
def create_initial_state(
    query: str,
    user_id: Optional[str] = None,
    session_id: Optional[str] = None,
    organizer_id: Optional[str] = None
) -> AppState:
    """
    Create initial state from input parameters.
    
    @param query: User query text
    @type query: str
    @param user_id: Optional user identifier
    @type user_id: Optional[str]
    @param session_id: Optional session identifier
    @type session_id: Optional[str]
    @param organizer_id: Optional organizer identifier
    @type organizer_id: Optional[str]
    @return: Initial state for processing
    @rtype: AppState
    """
    return AppState(
        user_id=user_id,
        session_id=session_id or str(uuid.uuid4()),
        correlation_id=str(uuid.uuid4()),
        organizer_id=organizer_id,
        query=query,
        messages=[],
        tool_calls=[],
        tool_results=[],
        errors=[],
        active_entities=[],
        user_language="en"  # Default, mem0 will update
    )


def extract_output_state(state: AppState) -> OutputState:
    """
    Extract output state from internal state.
    
    @param state: Internal application state
    @type state: AppState
    @return: Output state for client
    @rtype: OutputState
    """
    detected_intent = state.get("detected_intent", IntentType.UNKNOWN)
    if isinstance(detected_intent, IntentType):
        intent_value = detected_intent.value
    elif isinstance(detected_intent, str):
        intent_value = detected_intent
    else:
        intent_value = "unknown"
    
    return OutputState(
        response=state.get("response", ""),
        response_metadata=state.get("response_metadata", {}),
        session_id=state.get("session_id", ""),
        detected_intent=intent_value,
        confidence_score=state.get("confidence_score", 0.0),
        language_used=state.get("user_language", "en")
    )
