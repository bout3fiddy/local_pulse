# Recipe 013: Conversation History Implementation

**Objective**: Implement comprehensive conversation history management that preserves context, enables learning, and supports multi-turn interactions.

## Context

Building on Recipe 008 (Sessions & Conversations), we need to implement the complete conversation flow that:

- Maintains full conversation context
- Enables context-aware responses
- Supports conversation branching
- Provides history search and replay
- Integrates with user profiles

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                 MainAgent                            │
│            (Conversation Orchestrator)               │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           ConversationManager                        │
│         (High-level conversation logic)              │
│  - Context building                                  │
│  - Turn management                                   │
│  - Memory synthesis                                  │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ ConversationsCol  │     │   SessionsCol        │
│ (Long-term)       │     │   (Active)           │
└───────────────────┘     └──────────────────────┘
```

## Implementation Steps

### Step 1: Conversation Manager

Create `de_onderbuik_v4/core/conversation/conversation_manager.py`:

```python
"""
Conversation Manager - Stateful Multi-turn Conversation Orchestration

Purpose:
    Manages conversation flow with context preservation, memory synthesis,
    and intelligent turn management for natural interactions.

Critical Components:
    - ConversationManager: Main conversation orchestrator
    - ContextBuilder: Assembles relevant context for each turn
    - MemorySynthesizer: Extracts key information for long-term memory
    - TurnManager: Handles conversation flow and branching

Navigation Guide:
    1. Start with process_turn() for main flow
    2. See build_context() for context assembly
    3. Check synthesize_memory() for information extraction
    4. Review manage_branches() for conversation paths

Design Decisions:
    - Sliding window context (last 10 turns)
    - Automatic memory synthesis after 5 turns
    - Soft branching with context preservation
    - Trade-off: Context size vs. response latency

Dependencies:
    - Used by: MainAgent, API endpoints
    - Depends on: ConversationsCollection, SessionManager
    - External: None

Example Usage:
    manager = ConversationManager()
    response = await manager.process_turn(
        user_id=user_id,
        session_id=session_id,
        message="What events are happening tonight?",
        conversation_history=history
    )
"""
```

**Key Methods**:

1. `process_turn(user_id, session_id, message, history)`

   - Process a conversation turn with full context
   - Returns response with updated context

2. `build_context(user_id, session_id, message)`

   - Assembles relevant context from multiple sources
   - Includes user preferences, session state, and history

3. `synthesize_memory(conversation_turns)`

   - Extracts key information for long-term storage
   - Creates summary of important points

4. `get_conversation_history(user_id, limit=10)`

   - Retrieves past conversations
   - Supports pagination and filtering

5. `search_conversations(user_id, query)`

   - Semantic search through conversation history
   - Returns relevant past interactions

6. `branch_conversation(session_id, branch_point)`
   - Creates new conversation branch
   - Preserves original context

### Step 2: Context Builder

Create `de_onderbuik_v4/core/conversation/context_builder.py`:

```python
"""
Context Builder - Intelligent Context Assembly for Conversations

Purpose:
    Builds rich context for each conversation turn by combining
    user profile, session state, conversation history, and domain knowledge.

Critical Components:
    - ContextAssembler: Main context building logic
    - RelevanceScorer: Determines what context to include
    - ContextCompressor: Optimizes context size
    - EntityTracker: Maintains entity continuity

Navigation Guide:
    1. Start with build() for main assembly
    2. See score_relevance() for selection logic
    3. Check compress_context() for optimization
    4. Review track_entities() for continuity

Design Decisions:
    - Dynamic context window (2K-8K tokens)
    - Relevance-based inclusion
    - Entity deduplication
    - Trade-off: Context richness vs. token cost

Example Usage:
    builder = ContextBuilder()
    context = await builder.build(
        user_id=user_id,
        session=session,
        message=message,
        max_tokens=4000
    )
"""
```

**Context Sources**:

1. **User Context**

   - Profile preferences
   - Interaction history
   - Learned preferences

2. **Session Context**

   - Current topic
   - Recent queries
   - Active filters

3. **Conversation Context**

   - Last N turns
   - Mentioned entities
   - Unresolved questions

4. **Domain Context**
   - Relevant events
   - Venue information
   - Time-sensitive data

### Step 3: Memory Synthesis

Create `de_onderbuik_v4/core/conversation/memory_synthesis.py`:

```python
"""
Memory Synthesis - Extract and Store Conversation Insights

Purpose:
    Synthesizes conversation content into structured memories
    for long-term retention and future reference.

Critical Components:
    - MemorySynthesizer: Main synthesis logic
    - InformationExtractor: Extracts key facts
    - PreferenceDetector: Identifies preferences
    - IntentClassifier: Understands user goals

Design Decisions:
    - Synthesis every 5 turns
    - Structured extraction with schemas
    - Preference confidence scoring
    - Trade-off: Processing cost vs. memory quality

Example Usage:
    synthesizer = MemorySynthesizer()
    memories = await synthesizer.synthesize(
        conversation_turns=turns,
        user_profile=profile
    )
"""
```

**Extracted Information**:

```python
@dataclass
class ConversationMemory:
    # Identity
    memory_id: str
    conversation_id: str
    user_id: str

    # Temporal
    timestamp: datetime
    turn_range: Tuple[int, int]

    # Content
    summary: str
    key_facts: List[str]
    entities: List[Entity]

    # Preferences
    expressed_preferences: Dict[str, Any]
    preference_confidence: Dict[str, float]

    # Intent
    primary_intent: str
    secondary_intents: List[str]

    # Outcome
    resolved: bool
    satisfaction_score: Optional[float]
```

### Step 4: Conversation Flow Control

Create `de_onderbuik_v4/core/conversation/flow_controller.py`:

```python
"""
Conversation Flow Controller - Natural Conversation Management

Purpose:
    Controls conversation flow with natural transitions,
    clarifications, and multi-turn interactions.

Critical Components:
    - FlowController: Main flow management
    - ClarificationManager: Handles ambiguity
    - TopicTracker: Maintains topic continuity
    - TransitionHandler: Smooth topic changes

Design Decisions:
    - Implicit topic tracking
    - Proactive clarifications
    - Natural transitions
    - Trade-off: Clarity vs. conversation length
"""
```

**Flow Patterns**:

1. **Linear Flow**: Simple question → answer
2. **Clarification Flow**: Ambiguous → clarify → answer
3. **Exploration Flow**: Broad → refine → specific
4. **Branch Flow**: Topic A → digression → return to A
5. **Multi-step Flow**: Complex task across multiple turns

### Step 5: History Search & Replay

Create `de_onderbuik_v4/core/conversation/history_search.py`:

```python
"""
Conversation History Search - Semantic Search Through Past Conversations

Purpose:
    Enables semantic search through conversation history
    to find relevant past interactions and learned information.

Critical Components:
    - HistorySearcher: Main search interface
    - QueryExpander: Expands search queries
    - ResultRanker: Ranks by relevance and recency
    - PrivacyFilter: Ensures data privacy

Design Decisions:
    - Semantic + keyword hybrid search
    - Recency bias in ranking
    - Privacy-preserving aggregation
    - Trade-off: Search depth vs. performance
"""
```

**Search Capabilities**:

1. `search_by_topic(user_id, topic)` - Find conversations about topic
2. `search_by_entity(user_id, entity)` - Find mentions of entity
3. `search_by_date_range(user_id, start, end)` - Time-based search
4. `find_similar_conversations(conversation_id)` - Find similar discussions
5. `get_conversation_summary(conversation_id)` - Get AI summary

### Step 6: Conversation API Endpoints

Create `de_onderbuik_v4/api/routes/conversation.py`:

```python
"""
Conversation API Routes - Conversation Management Endpoints

Purpose:
    REST API endpoints for conversation operations including
    history retrieval, search, and management.

Endpoints:
    GET /conversations - List user conversations
    GET /conversations/{id} - Get specific conversation
    POST /conversations/search - Search conversations
    DELETE /conversations/{id} - Delete conversation
    GET /conversations/{id}/summary - Get AI summary
    POST /conversations/{id}/branch - Create branch
"""
```

## Data Flow

```mermaid
sequenceDiagram
    participant U as User
    participant A as API
    participant CM as ConversationManager
    participant CB as ContextBuilder
    participant S as SessionManager
    participant CC as ConversationsCollection

    U->>A: Send message
    A->>CM: process_turn()
    CM->>S: get_session()
    CM->>CB: build_context()
    CB->>CC: get_history()
    CB->>CM: context
    CM->>CM: generate_response()
    CM->>CC: save_turn()
    CM->>S: update_session()
    CM->>A: response
    A->>U: Display response
```

## Context Management Strategy

### Context Window Sizing

```python
def calculate_context_window(message_length: int, history_depth: int) -> int:
    """
    Dynamic context window based on input.

    Rules:
    - Minimum: 2000 tokens (basic context)
    - Maximum: 8000 tokens (rich context)
    - Scale with conversation depth
    """
    base = 2000
    per_turn = 200
    message_buffer = message_length * 2

    return min(
        base + (history_depth * per_turn) + message_buffer,
        8000
    )
```

### Context Priority

1. **Critical** (always include):

   - Current message
   - User language preference
   - Active session state

2. **Important** (include if space):

   - Last 5 conversation turns
   - User preferences
   - Current entities

3. **Useful** (include if ample space):
   - Older conversation turns
   - Related past conversations
   - Learned patterns

## Memory Management

### Short-term Memory (Session)

- Lives for 30 minutes
- Contains current context
- Fast access from cache

### Long-term Memory (Conversations)

- Persisted indefinitely
- Synthesized and compressed
- Searchable

### Working Memory (Turn)

- Single turn context
- Includes relevant history
- Discarded after response

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_conversation_manager.py
- test_process_single_turn
- test_process_multi_turn
- test_context_building
- test_memory_synthesis
- test_conversation_branching
- test_history_search

# tests/unit/test_context_builder.py
- test_context_assembly
- test_relevance_scoring
- test_context_compression
- test_entity_tracking

# tests/unit/test_memory_synthesis.py
- test_information_extraction
- test_preference_detection
- test_intent_classification
- test_summary_generation
```

### Integration Tests

```python
# tests/integration/test_conversation_flow.py
- test_complete_conversation
- test_context_preservation
- test_topic_transitions
- test_clarification_flow
- test_multi_user_conversation
- test_conversation_search
```

## Performance Targets

- Turn processing: < 200ms (excluding LLM)
- Context building: < 50ms
- Memory synthesis: < 100ms
- History search: < 100ms
- Conversation load: < 30ms

## Configuration

```python
# config/conversation.py
CONVERSATION_CONFIG = {
    'max_context_tokens': 8000,
    'min_context_tokens': 2000,
    'history_window': 10,  # turns
    'synthesis_interval': 5,  # turns
    'entity_memory': 20,  # remembered entities
    'search_limit': 50,  # max search results
    'summary_model': 'gemini-2.5-flash-lite',
    'branch_preservation': True,
    'auto_summarize': True
}
```

## Error Handling

```python
class ConversationErrors:
    SESSION_EXPIRED = "Session has expired"
    CONTEXT_TOO_LARGE = "Context exceeds token limit"
    CONVERSATION_NOT_FOUND = "Conversation not found"
    SYNTHESIS_FAILED = "Failed to synthesize memory"
    SEARCH_FAILED = "Conversation search failed"
    BRANCH_FAILED = "Cannot branch at this point"
```

## Privacy Considerations

1. **Data Retention**

   - User can delete any conversation
   - Automatic cleanup after 2 years
   - Export functionality for GDPR

2. **Access Control**

   - Users see only their conversations
   - Admin access logged and audited
   - Shared conversations require consent

3. **Anonymization**
   - PII detection in synthesis
   - Automatic redaction in exports
   - Aggregated analytics only

## Success Criteria

- [x] Multi-turn conversations working
- [x] Context preservation across turns
- [x] Memory synthesis functional
- [x] Conversation search operational
- [x] History retrieval working
- [x] Performance targets met
- [x] Privacy controls implemented
- [x] All tests passing

## Notes

- Start with basic turn management
- Add context building incrementally
- Memory synthesis can be async
- Search can use simple matching initially
- Branch support optional for MVP
