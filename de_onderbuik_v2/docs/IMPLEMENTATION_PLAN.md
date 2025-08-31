# De Onderbuik v2 - Implementation Plan

**Last Updated:** December 2024  
**Status:** Core Functionality Working, Major Enhancements Needed  
**Priority:** HIGH - Conversation Context & Memory

## 🎯 Current System Status

### ✅ What's Working

- Image processing and deduplication
- Basic query processing (text search)
- Cost tracking and monitoring
- API endpoints functional
- Raw event storage and enrichment

### ⚠️ What Needs Work

- **No conversation memory** - Each query is isolated
- **No context understanding** - Cannot handle follow-up questions
- **Limited query capabilities** - Firestore indexes needed
- **No automatic enrichment** - Manual script required

## 📊 Priority Matrix

| Issue                     | Severity    | Impact          | Effort | Priority       | Status  |
| ------------------------- | ----------- | --------------- | ------ | -------------- | ------- |
| #1: Conversation Memory   | 🔴 Critical | User Experience | High   | P0 - Immediate | 🔧 TODO |
| #2: Context Understanding | 🔴 Critical | Core Feature    | Medium | P0 - Immediate | 🔧 TODO |
| #3: Auto-Enrichment       | 🟡 Medium   | Data Pipeline   | Medium | P1 - High      | 🔧 TODO |
| #4: Firestore Indexes     | 🟡 Medium   | Query Features  | Low    | P2 - Manual    | 🔧 TODO |
| #5: Vector Search         | 🟢 Low      | Advanced Search | High   | P3 - Future    | 🔧 TODO |

## 🔴 Critical Issue #1: No Conversation Memory

### Problem

The system cannot maintain conversation context between queries:

- "Where is this event?" fails after showing an event
- Cannot reference previous messages
- No entity tracking across queries
- Each interaction is completely isolated

### Evidence

```
User: analyze image.jpg
Bot: Event found: LOOSE ENDS at Utrecht
User: where is this event?
Bot: No results found for "where is this event?"  ❌
```

### Solution Required

Implement conversation memory system with:

1. **Session Management** - Track conversation sessions
2. **Entity Tracking** - Remember discussed events/venues/artists
3. **Context Window** - Maintain last N messages
4. **Reference Resolution** - Resolve "this", "that", "it"

### Implementation Approach

See [CONVERSATION_MEMORY_IMPLEMENTATION.md](./CONVERSATION_MEMORY_IMPLEMENTATION.md) for detailed plan.

Key components:

```python
# Conversation Memory Service
class ConversationMemory:
    - Track messages and entities
    - Resolve references
    - Maintain context window

# Intent Resolver with LLM
class IntentResolver:
    - Understand query with context
    - Resolve pronouns to entities
    - Generate self-contained queries
```

## 🔴 Critical Issue #2: No Intent Understanding

### Problem

Queries are processed literally without understanding intent:

- "tell me about loose ends" doesn't find the LOOSE ENDS event
- No query reformulation based on context
- Cannot handle variations in phrasing

### Solution Required

LLM-powered intent classification and query reformulation:

```python
async def understand_query(user_input: str, context: dict) -> dict:
    """
    Use LLM to:
    1. Classify intent (search, details, follow-up, clarification)
    2. Extract entities
    3. Reformulate query with context
    4. Suggest responses
    """
```

### Implementation Steps

1. Create intent classification prompts
2. Integrate OpenRouter for understanding
3. Build query reformulation pipeline
4. Add response generation templates

## 🟡 Issue #3: No Automatic Enrichment Pipeline

### Problem

Raw events aren't automatically enriched:

- Manual script execution required
- No event-driven workflow
- Delays in data availability

### Solution

Implement automatic enrichment trigger:

```python
# In image processing completion
async def after_image_processed(event_id: str):
    # Trigger enrichment workflow
    await trigger_enrichment_pipeline(event_id)

# Background task for enrichment
async def enrich_raw_event(event_id: str):
    raw_event = await get_raw_event(event_id)
    enriched = await process_enrichment(raw_event)
    await store_enriched_event(enriched)
```

## 🟡 Issue #4: Firestore Composite Indexes

### Problem

Structured queries fail without indexes:

- "events in utrecht" requires venue_city + event_date index
- Date range queries need indexes
- Price filtering needs indexes

### Solution

1. Create index configuration file
2. Script to auto-create needed indexes
3. Fallback to text search when index missing

```yaml
# firestore.indexes.json
{
  "indexes":
    [
      {
        "collectionGroup": "enriched_events",
        "fields":
          [
            { "fieldPath": "venue_city", "mode": "ASCENDING" },
            { "fieldPath": "event_date", "mode": "ASCENDING" },
          ],
      },
    ],
}
```

## 📋 Detailed Implementation Roadmap

### Phase 1: Conversation Memory Foundation (Week 1-2)

#### 1.1 Core Memory Service

**Location:** `de_onderbuik_v2/services/conversation_memory.py`

```python
from typing import Dict, List, Optional, Any
from datetime import datetime
import asyncio
from dataclasses import dataclass, field
import redis.asyncio as redis

@dataclass
class ConversationMemory:
    """
    Core memory management with Redis persistence.
    Inspired by conversation_memory_poc.py but production-ready.
    """
    session_id: str
    redis_client: redis.Redis
    memory_window: int = 10
    entity_ttl: int = 300  # 5 minutes

    async def initialize(self):
        """Load existing session or create new."""
        # Check Redis for existing session
        # Load messages and entities if exists

    async def add_message(self, role: str, content: str, metadata: Dict = None):
        """Add message with entity extraction."""
        # Store in Redis with TTL
        # Extract entities using patterns from POC
        # Update context window

    async def resolve_references(self, text: str) -> str:
        """
        Resolve pronouns using regex patterns from POC.
        Pattern examples:
        - r'\b(this|that|the)\s+event\b'
        - r'\bwhere is (it|this|that)\b'
        """
        # Implementation similar to POC but with Redis caching
```

#### 1.2 Entity Extraction Service

**Location:** `de_onderbuik_v2/services/entity_extractor.py`

```python
class EntityExtractor:
    """Extract and classify entities from text and metadata."""

    ENTITY_PATTERNS = {
        'event': r'(?:event|festival|concert|show):\s*([^,\n]+)',
        'venue': r'(?:at|venue|location):\s*([^,\n]+)',
        'date': r'(?:on|date|when):\s*([^,\n]+)',
        'artist': r'(?:featuring|artist|performer):\s*([^,\n]+)'
    }

    async def extract_from_response(self, response: Dict) -> Dict[str, List[Entity]]:
        """Extract entities from API responses."""
        # Parse event_data, results, metadata
        # Return categorized entities

    async def extract_from_text(self, text: str) -> Dict[str, List[str]]:
        """Extract entities from user queries."""
        # Use NER or pattern matching
        # Return potential entities for validation
```

#### 1.3 Session Management

**Location:** `de_onderbuik_v2/services/session_manager.py`

```python
class SessionManager:
    """Manage conversation sessions with Redis backend."""

    def __init__(self, redis_url: str):
        self.redis = redis.from_url(redis_url)
        self.sessions: Dict[str, ConversationMemory] = {}

    async def get_or_create_session(self, session_id: str) -> ConversationMemory:
        """Get existing or create new session."""
        # Check in-memory cache first
        # Load from Redis if not cached
        # Create new if doesn't exist

    async def persist_session(self, session_id: str):
        """Save session to Redis with TTL."""
        # Serialize conversation memory
        # Store with configurable TTL
```

**Tests to Create:**

- `tests/unit/test_conversation_memory.py`
- `tests/unit/test_entity_extraction.py`
- `tests/integration/test_session_persistence.py`

### Phase 2: Intent Understanding with LLM (Week 2-3)

#### 2.1 Intent Classification Service

**Location:** `de_onderbuik_v2/services/intent_classifier.py`

```python
from de_onderbuik_v2.clients.llm.openrouter_client import OpenRouterClient
from de_onderbuik_v2.prompts.loader import load_prompt

class IntentClassifier:
    """Classify user intent with conversation context."""

    INTENT_TYPES = [
        'search_events',      # Looking for events
        'get_details',        # Want more info about specific event
        'follow_up',          # Referring to previous context
        'clarification',      # Unclear, needs more info
        'navigation',         # Directions, location queries
        'booking',           # Ticket/reservation queries
    ]

    def __init__(self, openrouter_client: OpenRouterClient):
        self.llm_client = openrouter_client
        self.prompt_template = load_prompt('intent_classification')

    async def classify(
        self,
        query: str,
        context: str,
        entities: Dict[str, List[str]]
    ) -> Dict:
        """
        Returns:
        {
            'intent': 'follow_up',
            'confidence': 0.95,
            'entities_referenced': ['LOOSE ENDS'],
            'needs_context': True,
            'suggested_action': 'query_with_context'
        }
        """
        # Build prompt with context
        # Call LLM with structured output
        # Parse and validate response
```

#### 2.2 Query Reformulation Pipeline

**Location:** `de_onderbuik_v2/services/query_reformulator.py`

```python
class QueryReformulator:
    """Reformulate queries using context and intent."""

    async def reformulate(
        self,
        original_query: str,
        intent: Dict,
        memory: ConversationMemory
    ) -> Dict:
        """
        Transform vague queries into actionable searches.

        Example:
        Input: "what about tomorrow?"
        Context: Previously discussed LOOSE ENDS event
        Output: {
            'reformulated': 'LOOSE ENDS event schedule for tomorrow',
            'search_params': {
                'event_name': 'LOOSE ENDS',
                'date_filter': 'tomorrow'
            }
        }
        """
        # Apply reference resolution from memory
        # Add context from intent classification
        # Generate structured search params
```

#### 2.3 Response Generation Templates

**Location:** `de_onderbuik_v2/services/response_generator.py`

```python
class ResponseGenerator:
    """Generate contextual responses based on intent and results."""

    RESPONSE_TEMPLATES = {
        'follow_up_location': "The {event_name} is at {venue_name} in {city}. {additional_info}",
        'follow_up_time': "{event_name} starts at {start_time} on {date}.",
        'clarification_needed': "I found multiple options. Did you mean {options}?",
        'no_results_contextual': "I couldn't find {query_interpretation}. Would you like to search for {suggestions}?"
    }

    async def generate(
        self,
        results: Any,
        intent: Dict,
        memory: ConversationMemory
    ) -> str:
        """Generate natural language response."""
        # Select template based on intent
        # Fill with results and context
        # Add follow-up suggestions
```

**Prompt Files to Create:**

- `prompts/intent_classification.yaml`
- `prompts/query_reformulation.yaml`
- `prompts/context_extraction.yaml`

### Phase 3: Stateful API Integration (Week 3-4)

#### 3.1 Stateful Router

**Location:** `de_onderbuik_v2/api/routes/stateful.py`

```python
from fastapi import APIRouter, Depends, Header
from typing import Optional
import uuid

router = APIRouter(prefix="/api/v2", tags=["stateful"])

@router.post("/chat")
async def chat_endpoint(
    request: ChatRequest,
    session_id: Optional[str] = Header(None, alias="X-Session-ID"),
    session_manager: SessionManager = Depends(get_session_manager)
):
    """
    Stateful chat endpoint with memory.

    Request:
    {
        "message": "where is this event?",
        "include_context": true,
        "max_results": 5
    }

    Response:
    {
        "response": "LOOSE ENDS is at BETON-T in Utrecht",
        "results": [...],
        "session_id": "uuid",
        "context": {
            "entities_tracked": {...},
            "messages_in_memory": 5
        },
        "suggestions": ["Get directions", "See lineup", "Find similar events"]
    }
    """
    # Get or create session
    # Process with memory context
    # Return enriched response
```

#### 3.2 WebSocket Support for Real-time Chat

**Location:** `de_onderbuik_v2/api/routes/websocket.py`

```python
@router.websocket("/ws/chat/{session_id}")
async def websocket_chat(
    websocket: WebSocket,
    session_id: str,
    session_manager: SessionManager = Depends(get_session_manager)
):
    """Real-time chat with streaming responses."""
    await websocket.accept()
    memory = await session_manager.get_or_create_session(session_id)

    try:
        while True:
            # Receive message
            data = await websocket.receive_json()

            # Process with memory
            # Stream response tokens
            # Update memory
    except WebSocketDisconnect:
        await session_manager.persist_session(session_id)
```

#### 3.3 Memory Persistence Layer

**Location:** `de_onderbuik_v2/services/persistence.py`

```python
class PersistenceManager:
    """Handle Redis and Firestore persistence."""

    def __init__(self, redis_client: redis.Redis, firestore_client):
        self.redis = redis_client
        self.firestore = firestore_client

    async def save_conversation(self, session_id: str, memory: ConversationMemory):
        """Save to Redis (short-term) and Firestore (long-term)."""
        # Redis for active sessions (TTL 1 hour)
        # Firestore for conversation history

    async def load_conversation(self, session_id: str) -> Optional[ConversationMemory]:
        """Load from Redis or Firestore."""
        # Try Redis first (fast)
        # Fall back to Firestore
        # Hydrate memory object
```

### Phase 4: Enhanced CLI Experience (Week 4-5)

#### 4.1 Conversational CLI v2

**Location:** `de_onderbuik_v2/sdk/conversational_cli.py`

```python
class ConversationalCLI:
    """Enhanced CLI with full memory support."""

    def __init__(self):
        self.session_id = str(uuid.uuid4())
        self.api_client = APIClient(base_url=config.API_URL)
        self.memory_display = MemoryDisplay()  # Visual context indicator

    async def run(self):
        """Main conversation loop."""
        print(f"🧠 Session: {self.session_id[:8]}...")

        while True:
            # Display context indicator
            self.memory_display.show_context()

            # Get user input
            user_input = await self.get_input_with_autocomplete()

            # Process with stateful API
            response = await self.api_client.chat(
                message=user_input,
                session_id=self.session_id
            )

            # Display response with context
            self.display_response(response)

            # Show follow-up suggestions
            self.show_suggestions(response.suggestions)
```

#### 4.2 Context Visualization

**Location:** `de_onderbuik_v2/sdk/components/memory_display.py`

```python
class MemoryDisplay:
    """Visual representation of conversation context."""

    def show_context(self, memory: ConversationMemory):
        """
        Display context indicator:

        ┌─ Context ─────────────────────────┐
        │ 📍 Event: LOOSE ENDS              │
        │ 📍 Venue: BETON-T, Utrecht        │
        │ 📅 Date: Aug 23, 2025             │
        │ 💬 Messages: 5/10                 │
        └───────────────────────────────────┘
        """
        # Format and display current context
        # Show entity tracking
        # Indicate memory usage
```

#### 4.3 Intelligent Autocomplete

**Location:** `de_onderbuik_v2/sdk/components/autocomplete.py`

```python
class ContextualAutocomplete:
    """Autocomplete suggestions based on context."""

    def get_suggestions(self, partial: str, memory: ConversationMemory) -> List[str]:
        """
        Generate suggestions from:
        - Recent entities
        - Common follow-ups
        - Previous queries
        """
        suggestions = []

        # Add entity-based suggestions
        if "where" in partial.lower():
            if memory.current_event:
                suggestions.append(f"where is {memory.current_event['name']}")

        # Add contextual templates
        # Return ranked suggestions
```

## 🎯 Success Criteria

1. **Context Retention**: System remembers conversation context
2. **Follow-up Queries**: "Where is this event?" works after showing event
3. **Entity Tracking**: References to "that venue" resolve correctly
4. **Intent Understanding**: Natural variations understood
5. **User Experience**: Fluid conversation without repetition

## 🚀 Quick Wins

1. **Basic Memory** - Store last 5 messages in CLI session
2. **Simple References** - Map "this event" to last shown event
3. **Query Templates** - Pre-built reformulations for common patterns
4. **Context Display** - Show what system remembers

## 🛠️ Human Tasks - Infrastructure Setup

### Redis Setup (Required for Phase 1)

#### Railway Redis Service

```bash
# Add Redis to your Railway project
railway service add redis

# Redis will auto-provision with connection URL
# Railway automatically injects REDIS_URL environment variable
```

#### Environment Variables to Add

```bash
# .env file additions
REDIS_URL=redis://default:password@host:port  # From Railway
REDIS_SESSION_TTL=3600  # 1 hour default
REDIS_ENTITY_TTL=300    # 5 minutes default
CONVERSATION_MEMORY_WINDOW=10  # Messages to keep

# LLM Configuration for Intent Understanding
OPENROUTER_MODEL_INTENT="google/gemini-2.0-flash-lite"
OPENROUTER_MAX_CONTEXT_TOKENS=2000
OPENROUTER_INTENT_TEMPERATURE=0.3  # Lower for consistency

# Session Configuration
SESSION_TIMEOUT_SECONDS=3600
MAX_SESSIONS_PER_USER=5
ENABLE_WEBSOCKET_CHAT=true
```

#### Firestore Indexes to Create

```javascript
// firestore.indexes.json - Deploy with Firebase CLI
{
  "indexes": [
    {
      "collectionGroup": "conversation_sessions",
      "fields": [
        {"fieldPath": "session_id", "mode": "ASCENDING"},
        {"fieldPath": "last_active", "mode": "DESCENDING"}
      ]
    },
    {
      "collectionGroup": "enriched_events",
      "fields": [
        {"fieldPath": "venue_city", "mode": "ASCENDING"},
        {"fieldPath": "event_date", "mode": "ASCENDING"}
      ]
    }
  ]
}
```

### Dependencies Installation

```bash
# Run after updating pyproject.toml
poetry add redis "tiktoken>=0.5.0" "prompt-toolkit>=3.0.0"  # For autocomplete
poetry add --group dev pytest-asyncio pytest-redis
```

## 🏗️ Architecture Best Practices

### 1. Async-First Design (Following Current Pattern)

```python
# ✅ GOOD - Consistent with existing codebase
async def process_with_memory(query: str, memory: ConversationMemory):
    """All I/O operations use async/await."""
    # Parallel operations where possible
    results = await asyncio.gather(
        resolve_references(query, memory),
        classify_intent(query),
        extract_entities(query)
    )
    return results

# ❌ AVOID - Blocking operations
def blocking_redis_call():  # Don't do this
    return redis.get("key")  # Blocks event loop
```

### 2. Dependency Injection Pattern

```python
# services/dependencies.py
from functools import lru_cache

@lru_cache()
def get_redis_client() -> redis.Redis:
    """Singleton Redis client."""
    return redis.from_url(settings.REDIS_URL)

@lru_cache()
def get_session_manager() -> SessionManager:
    """Singleton session manager."""
    return SessionManager(get_redis_client())

# Use in FastAPI
@router.post("/chat")
async def chat(
    request: ChatRequest,
    session_manager: SessionManager = Depends(get_session_manager)
):
    # Clean dependency injection
```

### 3. Error Handling & Fallbacks

```python
class ConversationMemory:
    async def resolve_references(self, text: str) -> str:
        """Graceful degradation if Redis unavailable."""
        try:
            # Try Redis first
            cached = await self.redis.get(f"resolved:{text}")
            if cached:
                return cached
        except redis.RedisError:
            # Fall back to in-memory resolution
            logger.warning("Redis unavailable, using in-memory resolution")

        # Always return something useful
        return self._resolve_in_memory(text)
```

### 4. Testing Strategy

#### Unit Tests Structure

```python
# tests/unit/test_conversation_memory.py
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_reference_resolution():
    """Test pronoun resolution with mocked Redis."""
    mock_redis = AsyncMock()
    memory = ConversationMemory("test-session", mock_redis)

    # Add context
    memory.add_entity("event", "LOOSE ENDS", {"venue": "BETON-T"})

    # Test resolution
    result = await memory.resolve_references("where is this event?")
    assert result == "where is LOOSE ENDS?"

@pytest.mark.asyncio
async def test_entity_extraction():
    """Test entity extraction from responses."""
    extractor = EntityExtractor()
    response = {
        "event_data": {
            "event_name": "LOOSE ENDS",
            "venue": "BETON-T"
        }
    }

    entities = await extractor.extract_from_response(response)
    assert "event" in entities
    assert entities["event"][0].name == "LOOSE ENDS"
```

#### Integration Tests

```python
# tests/integration/test_stateful_api.py
@pytest.mark.asyncio
async def test_conversation_flow(test_client, redis_fixture):
    """Test complete conversation flow."""
    # First message - analyze image
    response1 = await test_client.post(
        "/api/v2/chat",
        json={"message": "analyze image.jpg"},
        headers={"X-Session-ID": "test-123"}
    )
    assert "LOOSE ENDS" in response1.json()["response"]

    # Follow-up - should have context
    response2 = await test_client.post(
        "/api/v2/chat",
        json={"message": "where is this event?"},
        headers={"X-Session-ID": "test-123"}
    )
    assert "BETON-T" in response2.json()["response"]
    assert "Utrecht" in response2.json()["response"]
```

## 📊 Performance Considerations

### Memory Management

```python
class ConversationMemory:
    """Efficient memory management."""

    MAX_MESSAGE_LENGTH = 500  # Truncate long messages
    MAX_ENTITIES_PER_TYPE = 5  # Keep only recent entities

    def _trim_message(self, content: str) -> str:
        """Truncate messages for storage."""
        if len(content) > self.MAX_MESSAGE_LENGTH:
            return content[:self.MAX_MESSAGE_LENGTH] + "..."
        return content

    def _expire_old_entities(self):
        """Remove entities older than TTL."""
        now = datetime.utcnow()
        for entity_type in self.entities:
            self.entities[entity_type] = [
                e for e in self.entities[entity_type]
                if (now - e.timestamp).seconds < self.entity_ttl
            ]
```

### Caching Strategy

```python
# services/cache_layer.py
class ConversationCache:
    """Multi-level caching for performance."""

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.local_cache = {}  # In-memory L1 cache
        self.cache_ttl = 60  # 1 minute local cache

    async def get_or_compute(self, key: str, compute_fn):
        """Cache with fallback computation."""
        # L1: Check local cache
        if key in self.local_cache:
            return self.local_cache[key]

        # L2: Check Redis
        cached = await self.redis.get(key)
        if cached:
            self.local_cache[key] = cached
            return cached

        # Compute and cache
        result = await compute_fn()
        await self.redis.setex(key, 300, result)
        self.local_cache[key] = result
        return result
```

## 🔄 Migration Strategy

### Gradual Migration Path

```python
# api/routes/hybrid.py
@router.post("/api/query")
async def hybrid_query_endpoint(
    request: QueryRequest,
    session_id: Optional[str] = Header(None)
):
    """
    Backward-compatible endpoint.
    Works with or without session/memory.
    """
    if session_id:
        # New path: Use memory
        memory = await get_memory(session_id)
        resolved_query = await memory.resolve_references(request.query)
        # Process with context
    else:
        # Old path: Direct query
        resolved_query = request.query
        # Process without context

    # Common processing
    results = await process_query(resolved_query)
    return results
```

### Feature Flags

```yaml
# config/features.yaml
features:
  conversation_memory:
    enabled: true
    rollout_percentage: 100 # Start with 10%, increase gradually

  intent_classification:
    enabled: true
    models:
      - "google/gemini-2.0-flash-lite"
    fallback_to_direct_search: true

  websocket_chat:
    enabled: false # Enable when ready
```

## 📋 Implementation Checklist

### Pre-Implementation

- [ ] Set up Redis on Railway
- [ ] Add environment variables
- [ ] Update pyproject.toml with dependencies
- [ ] Create Firestore indexes
- [ ] Set up feature flags

### Phase 1 Deliverables

- [ ] ConversationMemory class with tests
- [ ] Entity extraction service
- [ ] Session management with Redis
- [ ] Reference resolution working
- [ ] 80%+ test coverage

### Phase 2 Deliverables

- [ ] Intent classifier integrated
- [ ] Query reformulation pipeline
- [ ] Response generation templates
- [ ] LLM prompts optimized
- [ ] A/B testing for prompts

### Phase 3 Deliverables

- [ ] Stateful API endpoints
- [ ] WebSocket support
- [ ] Persistence layer complete
- [ ] Session management UI
- [ ] Monitoring dashboard

### Phase 4 Deliverables

- [ ] Enhanced CLI with memory
- [ ] Context visualization
- [ ] Autocomplete working
- [ ] User feedback collection
- [ ] Performance optimized

## 🎯 Success Metrics

### Technical Metrics

- **Latency**: < 200ms for reference resolution
- **Memory Usage**: < 10KB per session
- **Redis Operations**: < 5ms average
- **Cache Hit Rate**: > 80% for common queries

### User Experience Metrics

- **Context Success Rate**: 95% accurate reference resolution
- **Intent Classification**: 90% accuracy
- **User Satisfaction**: 4.5+ rating
- **Session Length**: 5+ messages average

## 📦 New Dependencies Needed

```toml
# Add to pyproject.toml
[tool.poetry.dependencies]
redis = "^5.0.0"  # Session storage
tiktoken = "^0.5.0"  # Token counting for context
prompt-toolkit = "^3.0.0"  # CLI autocomplete
websockets = "^12.0"  # WebSocket support

[tool.poetry.group.dev.dependencies]
pytest-asyncio = "^0.21.0"
pytest-redis = "^3.0.0"
locust = "^2.0.0"  # Load testing
```

## 🔗 Related Documentation

- [CONVERSATION_MEMORY_IMPLEMENTATION.md](./memory/CONVERSATION_MEMORY_IMPLEMENTATION.md) - Detailed memory system design
- [QUERY_SYSTEM_GUIDE.md](./query_system/QUERY_SYSTEM_GUIDE.md) - Current query capabilities
- [conversation_memory_poc.py](../services/conversation_memory_poc.py) - Working POC for reference
- [CODEBASE_ASSESSMENT.md](./assessment/CODEBASE_ASSESSMENT.md) - Architecture analysis

## 📝 Notes

**Architecture is sound** - The core system works well. We need to add the conversation layer on top of the existing functionality rather than rebuilding.

**Priority is UX** - Users expect conversational context. This is the most critical missing piece for a production-ready system.

**Leverage existing patterns** - The codebase already uses async/await, dependency injection, and clean separation. Continue these patterns in new code.

**Test extensively** - Each phase should have comprehensive tests before moving to the next. The POC shows the patterns work; now make them production-ready.
