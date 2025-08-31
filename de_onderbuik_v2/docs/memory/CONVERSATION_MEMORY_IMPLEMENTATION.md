# Conversation Memory & Context Implementation Plan

## 🎯 Problem Statement

The current conversational CLI lacks:

1. **Conversation memory** - Cannot reference previous messages or maintain context
2. **Intent understanding** - Queries are taken literally without context interpretation
3. **Entity tracking** - Doesn't remember what event/artist/venue was discussed
4. **Follow-up capabilities** - Can't handle queries like "where is this event?" after showing an event

## 📊 Current State Analysis

### What Exists:

- Basic `conversation_history` list (unused)
- Simple pattern matching for commands
- Direct API calls without context
- No LLM interpretation layer

### What's Missing:

- Conversation state management
- Entity resolution from context
- Intent classification with context
- Memory persistence across queries
- LLM-powered query reformulation

## 🏗️ Proposed Architecture

### 1. Conversation Memory Service

```python
# de_onderbuik_v2/services/conversation_memory.py

class ConversationMemory:
    """Manages conversation context and entity tracking."""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.messages = []  # Full conversation history
        self.entities = {}  # Tracked entities by type
        self.current_context = {}  # Active context window
        self.memory_window = 10  # Number of messages to keep in context

    def add_message(self, role: str, content: str, metadata: dict = None):
        """Add message to conversation history."""
        message = {
            "role": role,
            "content": content,
            "timestamp": datetime.utcnow(),
            "metadata": metadata or {}
        }
        self.messages.append(message)
        self._update_context()

    def extract_entities(self, message: dict):
        """Extract and track entities from message."""
        # Extract events, venues, artists, dates, locations
        # Store in self.entities with recency scoring

    def get_context_for_llm(self) -> str:
        """Format conversation context for LLM."""
        # Return last N messages with entity references
        # Include current tracked entities

    def resolve_reference(self, text: str) -> str:
        """Resolve references like 'this event', 'that venue'."""
        # Use entity tracking to replace pronouns with actual entities
```

### 2. Intent Understanding with LLM

```python
# de_onderbuik_v2/services/intent_resolver.py

class IntentResolver:
    """LLM-powered intent understanding with context."""

    async def understand_query(
        self,
        user_query: str,
        conversation_memory: ConversationMemory,
        openrouter_client: OpenRouterClient
    ) -> dict:
        """Understand user intent with conversation context."""

        # Build prompt with context
        prompt = f"""
        Conversation Context:
        {conversation_memory.get_context_for_llm()}

        Current Entities:
        - Last discussed event: {conversation_memory.entities.get('last_event')}
        - Last mentioned venue: {conversation_memory.entities.get('last_venue')}
        - Last image analyzed: {conversation_memory.entities.get('last_image')}

        User Query: "{user_query}"

        Tasks:
        1. Resolve any references (this, that, it) to specific entities
        2. Classify the intent (query_events, get_details, follow_up, clarification)
        3. Generate a self-contained search query if needed
        4. Extract any new entities mentioned

        Return JSON:
        {{
            "resolved_query": "the actual query with references resolved",
            "intent": "query_type",
            "entities": {{...}},
            "needs_clarification": false,
            "suggested_response": "natural response template"
        }}
        """

        # Call OpenRouter for understanding
        response = await openrouter_client.complete(prompt)
        return json.loads(response)
```

### 3. Enhanced Conversational CLI

```python
# de_onderbuik_v2/sdk/conversational_cli_v2.py

class ConversationalCLIv2:
    """Enhanced CLI with conversation memory and LLM understanding."""

    def __init__(self):
        self.session_id = str(uuid.uuid4())
        self.memory = ConversationMemory(self.session_id)
        self.intent_resolver = IntentResolver()
        self.openrouter_client = OpenRouterClient()

    async def process_user_input(self, user_input: str):
        """Process with context awareness."""

        # 1. Add to conversation memory
        self.memory.add_message("user", user_input)

        # 2. Understand intent with context
        intent_result = await self.intent_resolver.understand_query(
            user_input,
            self.memory,
            self.openrouter_client
        )

        # 3. Handle based on intent
        if intent_result['intent'] == 'follow_up':
            # Use resolved query with entities from context
            query = intent_result['resolved_query']
        elif intent_result['intent'] == 'clarification':
            # Ask for clarification
            await self.ask_clarification(intent_result['suggested_response'])
            return

        # 4. Execute the resolved query
        results = await self.execute_query(query)

        # 5. Update memory with results
        self.memory.add_message("assistant", results, {
            "entities_found": self.extract_entities_from_results(results)
        })

        # 6. Generate contextual response
        response = await self.generate_response(results, intent_result)
        return response
```

### 4. Stateful Query Processing

```python
# de_onderbuik_v2/api/routes/stateful_router.py

@router.post("/stateful_query")
async def stateful_query_endpoint(
    query: str,
    session_id: str,
    conversation_context: Optional[List[dict]] = None
):
    """Process query with conversation context."""

    # Load or create session memory
    memory = await load_session_memory(session_id)

    # Resolve references and understand intent
    resolved = await resolve_with_context(query, memory)

    # Execute the resolved query
    if resolved['needs_context_from_previous']:
        # Merge with previous results
        results = await merge_with_previous_results(
            resolved['query'],
            memory.last_results
        )
    else:
        results = await execute_query(resolved['query'])

    # Update session memory
    memory.update(query, results)
    await save_session_memory(session_id, memory)

    return {
        "results": results,
        "context": memory.get_context_summary(),
        "suggestions": generate_follow_up_suggestions(results, memory)
    }
```

## 🔄 Implementation Phases

### Phase 1: Basic Memory (Week 1)

1. Implement `ConversationMemory` class
2. Track entities from API responses
3. Store last N messages in memory
4. Basic pronoun resolution ("this event" → last mentioned event)

### Phase 2: LLM Integration (Week 2)

1. Create `IntentResolver` with OpenRouter
2. Build context-aware prompts
3. Implement query reformulation
4. Add entity extraction from user queries

### Phase 3: Stateful API (Week 3)

1. Add session management to API
2. Create stateful query endpoint
3. Implement memory persistence (Redis/Firestore)
4. Add conversation context to all responses

### Phase 4: Enhanced CLI (Week 4)

1. Update CLI to use new stateful API
2. Add conversation flow management
3. Implement clarification dialogues
4. Add follow-up suggestions

## 🎯 Example Interactions

### Before (Current State):

```
User: analyze image.jpg
Bot: Event found: LOOSE ENDS at Utrecht
User: where is this event?
Bot: No results found for "where is this event?"  ❌
```

### After (With Memory):

```
User: analyze image.jpg
Bot: Event found: LOOSE ENDS festival at BETON-T, Utrecht
     [Memory: Tracks LOOSE ENDS, Utrecht, BETON-T]

User: where is this event?
     [Intent: Asking location of LOOSE ENDS]
     [Resolved: "where is LOOSE ENDS festival Utrecht"]
Bot: LOOSE ENDS is at BETON-T in Utrecht, Steenovenweg 1
     The festival runs from Sept 11-14. Would you like directions?

User: what artists are playing?
     [Intent: Artist lineup for LOOSE ENDS]
Bot: The lineup includes: THE BUG CLUB, BOWL, CROWS, and 5 more...
     Would you like details on any specific artist?
```

## 📦 Required Dependencies

```toml
# Add to pyproject.toml
redis = "^5.0.0"  # For session memory
tiktoken = "^0.5.0"  # For token counting
```

## 🔧 Configuration

```yaml
# config/conversation.yaml
conversation:
  memory_window: 10 # Messages to keep in context
  entity_ttl: 300 # Seconds to keep entities in focus
  session_timeout: 3600 # Session expiry in seconds

  llm:
    model: "google/gemini-2.5-flash-lite"
    max_context_tokens: 2000
    temperature: 0.3 # Lower for consistency

  prompts:
    intent_classification: prompts/intent_classifier.yaml
    entity_resolution: prompts/entity_resolver.yaml
    response_generation: prompts/response_generator.yaml
```

## 🧪 Testing Strategy

### Unit Tests:

- Memory operations (add, retrieve, expire)
- Entity extraction and tracking
- Reference resolution
- Context window management

### Integration Tests:

- Multi-turn conversations
- Context carryover
- Entity persistence
- Session management

### E2E Tests:

- Complete conversation flows
- Image analysis → follow-up queries
- Query refinement dialogues
- Error recovery with context

## 📊 Success Metrics

1. **Context Retention**: 95% accurate reference resolution
2. **Intent Accuracy**: 90% correct intent classification
3. **User Satisfaction**: Reduced clarification requests by 60%
4. **Query Success**: 80% successful follow-up queries
5. **Performance**: < 200ms for context resolution

## 🚀 Deployment Considerations

1. **Session Storage**: Redis for fast access, Firestore for persistence
2. **Memory Limits**: Cap conversation history at 50 messages
3. **Privacy**: Clear sessions after 24 hours
4. **Scalability**: Stateless API with external session store
5. **Monitoring**: Track context usage and resolution accuracy

## 🔗 Integration Points

1. **API Changes**:

   - New `/api/stateful_query` endpoint
   - Session ID in all requests
   - Context in all responses

2. **CLI Changes**:

   - Session management
   - Context display
   - Follow-up suggestions

3. **Database**:
   - New `conversation_sessions` collection
   - Entity tracking tables
   - Query history with context

## 📝 Next Steps

1. Review and approve architecture
2. Set up development branch
3. Implement Phase 1 (Basic Memory)
4. Test with real conversations
5. Iterate based on user feedback
