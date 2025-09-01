# Phase 5: Conversation Graph with Hybrid Search — Code Directives

## Objective

Build the conversation system that combines semantic search with metadata filtering to retrieve relevant contexts and generate accurate, contextual responses using LangGraph.

## Critical Decisions & Rationale

### 1. Hybrid Search Architecture

**Directive**: Implement parallel semantic and metadata search with intelligent result merging and score normalization.

```python
# Hybrid search implementation:
class HybridSearchService:
    def __init__(self):
        self.vector_store = PineconeAdapter()
        self.metadata_store = FirestoreAdapter()
        self.reranker = CrossEncoderReranker()

    async def search(self,
                     query: str,
                     filters: Optional[Dict] = None,
                     top_k: int = 10) -> List[SearchResult]:
        """Execute hybrid search with optional filters."""

        # Parse query for implicit filters
        extracted_filters = await self.extract_query_filters(query)
        combined_filters = {**extracted_filters, **(filters or {})}

        # Parallel search strategies
        tasks = []

        # Always do semantic search
        tasks.append(self.semantic_search(query, top_k=top_k*2))

        # Add filtered search if filters present
        if combined_filters:
            tasks.append(self.metadata_search(combined_filters, top_k=top_k))

        # Execute searches in parallel
        results = await asyncio.gather(*tasks)

        # Merge and rerank results with normalized scores
        merged = self.merge_results(*results)
        reranked = await self.reranker.rerank(query, merged, top_k=top_k)

        return reranked

    async def extract_query_filters(self, query: str) -> Dict:
        """Extract implicit filters from natural language query."""

        prompt = """
        Extract search filters from this query.
        Return JSON with any of: city, date, venue_name, price_max
        Only extract if explicitly mentioned.
        Query: {query}
        """

        response = await self.llm.complete(
            prompt.format(query=query),
            response_format={"type": "json_object"},
            temperature=0.1
        )

        return json.loads(response)

    def merge_results(self, *result_sets) -> List[SearchResult]:
        """Intelligently merge results from different search methods with score normalization."""

        seen = {}
        merged = []

        for result_idx, results in enumerate(result_sets):
            for result in results:
                # Normalize scores to 0-1 range
                if result_idx == 0:  # Semantic search results
                    # Assuming semantic scores are already 0-1 (cosine similarity)
                    normalized_score = result.score
                else:  # Metadata search results
                    # Direct metadata matches get high default score
                    normalized_score = 1.0 if not hasattr(result, 'score') else result.score

                if result.id not in seen:
                    result.score = normalized_score
                    seen[result.id] = result
                    merged.append(result)
                else:
                    # Combine scores if duplicate (weighted average)
                    # Metadata matches weighted higher (0.7) vs semantic (0.3)
                    if result_idx == 1:  # Metadata result
                        seen[result.id].score = (seen[result.id].score * 0.3 + normalized_score * 0.7)
                    else:
                        seen[result.id].score = max(seen[result.id].score, normalized_score)

        # Sort by final normalized score
        merged.sort(key=lambda x: x.score, reverse=True)
        return merged
```

**Why Hybrid Search**:

- Semantic search for conceptual queries
- Metadata filters for precise requirements
- Best of both approaches
- Handles diverse query types

**Alternatives Considered**:

- Pure semantic: Misses precise filters
- Pure metadata: No conceptual understanding
- Sequential: Slower than parallel

**Recommendation**: Always run semantic search, add metadata filtering when detected.

### 2. Query Understanding & Classification

**Directive**: Classify queries to optimize search strategy.

```python
# Query classification:
class QueryClassifier:
    def __init__(self):
        self.patterns = {
            "specific_event": [
                r"(what|when|where).*(happening|event|show)",
                r"(tell me about|details).*(at|on|in)"
            ],
            "general_search": [
                r"(find|show|search).*(events?|venues?|artists?)",
                r"(any|some).*(recommendations?|suggestions?)"
            ],
            "follow_up": [
                r"(what about|how about|and)",
                r"(tell me more|more info|also)"
            ]
        }

    async def classify_query(self,
                            query: str,
                            conversation_history: List[str]) -> QueryType:
        """Determine query type and intent."""

        # Check for follow-up patterns
        if self.is_follow_up(query, conversation_history):
            return QueryType(
                type="follow_up",
                requires_context=True,
                search_strategy="narrow"
            )

        # Check for specific patterns
        for query_type, patterns in self.patterns.items():
            for pattern in patterns:
                if re.search(pattern, query.lower()):
                    return QueryType(
                        type=query_type,
                        requires_context=query_type == "specific_event",
                        search_strategy=self.get_strategy(query_type)
                    )

        # Default to general search
        return QueryType(
            type="general_search",
            requires_context=False,
            search_strategy="broad"
        )

    def is_follow_up(self, query: str, conversation_history: List[Dict]) -> bool:
        """
        Determine if query is a follow-up to previous conversation.

        Logic:
        1. Check if conversation history exists and is not empty
        2. Check if last assistant message ended with a question
        3. Check if current query is short (< 5 words) and lacks question words
        4. Check if query contains pronouns referring to previous context
        """
        if not conversation_history or len(conversation_history) < 2:
            return False

        last_assistant_msg = None
        for msg in reversed(conversation_history):
            if msg.get("role") == "assistant":
                last_assistant_msg = msg.get("content", "")
                break

        # Check if last assistant message was a question
        ends_with_question = last_assistant_msg and last_assistant_msg.strip().endswith("?")

        # Check if query is short and conversational
        query_words = query.split()
        is_short = len(query_words) < 5

        # Check for continuation patterns
        continuation_words = ["yes", "no", "sure", "okay", "that", "those", "it", "them"]
        has_continuation = any(word.lower() in continuation_words for word in query_words)

        return (ends_with_question and is_short) or has_continuation

    def get_strategy(self, query_type: str) -> str:
        strategies = {
            "specific_event": "precise",  # Use filters heavily
            "general_search": "broad",    # Semantic focus
            "follow_up": "narrow"         # Build on context
        }
        return strategies.get(query_type, "broad")
```

**Why Query Classification**:

- Optimizes search parameters
- Improves response relevance
- Enables context-aware searches
- Reduces unnecessary processing

### 3. Context Assembly & Management

**Directive**: Assemble contexts intelligently while respecting token limits.

```python
# Context assembly:
class ContextAssembler:
    def __init__(self):
        self.max_context_tokens = 3200  # 40% of 8k window
        self.tokenizer = tiktoken.get_encoding("cl100k_base")

    async def assemble_context(self,
                              search_results: List[SearchResult],
                              user_context: Optional[str],
                              session_history: List[str]) -> AssembledContext:
        """Build optimal context for LLM."""

        # Priority order for context
        components = []
        token_budget = self.max_context_tokens

        # 1. User preferences (if exists)
        if user_context:
            user_tokens = self.count_tokens(user_context)
            if user_tokens < token_budget * 0.1:  # Max 10% for user
                components.append(("user", user_context))
                token_budget -= user_tokens

        # 2. Recent conversation (sliding window)
        history_context = self.compress_history(session_history, token_budget * 0.2)
        if history_context:
            history_tokens = self.count_tokens(history_context)
            components.append(("history", history_context))
            token_budget -= history_tokens

        # 3. Retrieved contexts (most relevant)
        context_items = []
        for result in search_results:
            context_tokens = self.count_tokens(result.content)

            if context_tokens > token_budget:
                # Compress if single item too large
                compressed = await self.compress_context(
                    result.content,
                    token_budget
                )
                context_items.append(compressed)
                break
            elif context_tokens <= token_budget:
                context_items.append(result.content)
                token_budget -= context_tokens
            else:
                break  # No more room

        components.append(("retrieved", "\n\n---\n\n".join(context_items)))

        # Assemble final context
        assembled = self.format_context(components)

        return AssembledContext(
            content=assembled,
            token_count=self.count_tokens(assembled),
            source_count=len(search_results),
            compressed=token_budget < 100
        )

    def compress_history(self, session_history: List[Dict], max_tokens: int) -> str:
        """
        Compress conversation history to fit token budget.

        Strategy:
        1. Take last 4 user/assistant exchanges (8 messages total)
        2. Format as condensed conversation summary
        3. Preserve key topics and decisions
        4. Return empty string if no meaningful history
        """
        if not session_history or len(session_history) < 2:
            return ""

        # Take last 8 messages (4 exchanges)
        recent_messages = session_history[-8:] if len(session_history) >= 8 else session_history

        # Format as concise summary
        summary_parts = []
        for i in range(0, len(recent_messages), 2):
            if i + 1 < len(recent_messages):
                user_msg = recent_messages[i]
                assistant_msg = recent_messages[i + 1]
                if user_msg.get("role") == "user" and assistant_msg.get("role") == "assistant":
                    user_content = user_msg.get("content", "")[:100]  # Truncate long messages
                    assistant_content = assistant_msg.get("content", "")[:150]
                    summary_parts.append(f"User asked: {user_content}\nAssistant: {assistant_content}")

        if not summary_parts:
            return ""

        compressed = "Recent conversation summary:\n" + "\n".join(summary_parts)

        # Ensure within token limit
        if self.count_tokens(compressed) > max_tokens:
            # Take only last 2 exchanges if too long
            compressed = "Recent conversation summary:\n" + "\n".join(summary_parts[-2:])

        return compressed

    async def compress_context(self, context: str, max_tokens: int) -> str:
        """Intelligently compress context to fit token limit."""

        prompt = f"""
        Summarize this context preserving key facts:
        - Event names, dates, venues
        - Prices and times
        - Artist information
        Maximum {max_tokens//4} words.

        Context: {context}
        """

        return await self.llm.complete(prompt, max_tokens=max_tokens)

    def format_context(self, components: List[Tuple[str, str]]) -> str:
        """Format context components for LLM consumption."""

        formatted_parts = []

        for component_type, content in components:
            if component_type == "user":
                formatted_parts.append(f"User preferences:\n{content}")
            elif component_type == "history":
                formatted_parts.append(f"Recent conversation:\n{content}")
            elif component_type == "retrieved":
                formatted_parts.append(f"Relevant information:\n{content}")

        return "\n\n".join(formatted_parts)
```

**Why This Assembly Strategy**:

- Prioritizes relevant information
- Manages token budget efficiently
- Preserves conversation context
- Compresses intelligently when needed

### 4. Conversation State Management

**Directive**: Maintain conversation state across turns using LangGraph.

```python
# Conversation state:
from typing import TypedDict, List, Optional

class ConversationState(TypedDict):
    # Input
    query: str
    user_id: Optional[str]
    session_id: str

    # Context
    search_results: List[SearchResult]
    assembled_context: str
    conversation_history: List[Dict]

    # Processing
    query_type: str
    extracted_filters: Dict

    # Output
    response: str
    response_chunks: List[str]  # For streaming accumulation
    citations: List[str]
    follow_up_suggestions: List[str]

    # Metadata
    processing_time_ms: int
    tokens_used: int
    search_strategy: str

# Conversation graph:
class ConversationGraph:
    def build_graph(self) -> StateGraph:
        """Build conversation processing graph."""

        workflow = StateGraph(ConversationState)

        # Add nodes
        workflow.add_node("classify_query", self.classify_query_node)
        workflow.add_node("search", self.search_node)
        workflow.add_node("assemble_context", self.assemble_context_node)
        workflow.add_node("generate_response", self.generate_response_node)
        workflow.add_node("extract_citations", self.citation_node)
        workflow.add_node("suggest_follow_ups", self.follow_up_node)

        # Linear flow with conditional branching
        workflow.set_entry_point("classify_query")

        workflow.add_conditional_edges(
            "classify_query",
            self.should_search,
            {
                "search": "search",
                "direct_response": "generate_response"
            }
        )

        workflow.add_edge("search", "assemble_context")
        workflow.add_edge("assemble_context", "generate_response")
        workflow.add_edge("generate_response", "extract_citations")
        workflow.add_edge("extract_citations", "suggest_follow_ups")
        workflow.add_edge("suggest_follow_ups", END)

        return workflow.compile()

    def should_search(self, state: ConversationState) -> str:
        """Determine if search is needed."""

        # Simple greetings don't need search
        if state["query_type"] == "greeting":
            return "direct_response"

        # Everything else needs context
        return "search"
```

**Why LangGraph for Conversations**:

- Clear state management
- Reusable node logic
- Easy to extend
- Built-in streaming support

### 5. Response Generation with Citations

**Directive**: Generate responses with inline citations to source contexts, supporting both streaming and citation extraction.

```python
# Response generation:
class ResponseGenerator:
    def __init__(self):
        # Model configuration handled in ai/config/models.py for conversation tasks

    async def generate_response_node(self, state: ConversationState) -> ConversationState:
        """
        Generate contextual response with streaming support and state accumulation.

        This node:
        1. Streams response chunks to the user in real-time
        2. Accumulates the full response in state for citation extraction
        3. Includes citation markers in the generated text
        """

        system_prompt = """
        You are a helpful event discovery assistant.
        Answer based ONLY on the provided context.
        Include [1], [2] style citations for facts.
        Be conversational but accurate.
        If information isn't in context, say so.
        """

        user_prompt = f"""
        Context:
        {state["assembled_context"]}

        Question: {state["query"]}

        Provide a helpful answer with citations.
        """

        # Initialize response accumulation
        state["response_chunks"] = []
        full_response = ""

        # Stream response while accumulating
        async for chunk in self.llm.stream_complete(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.7
        ):
            # Accumulate chunk
            chunk_text = chunk.content
            state["response_chunks"].append(chunk_text)
            full_response += chunk_text

            # The streaming happens at the API layer, not here
            # This node just accumulates the response

        # Store complete response for citation extraction
        state["response"] = full_response
        return state

    async def extract_citations_node(self, state: ConversationState) -> ConversationState:
        """
        Extract and validate citations from the complete response.

        Implementation Note: This order-based citation mapping is functional but fragile.
        Future enhancement should embed unique source IDs directly in the context
        and prompt the LLM to cite these IDs for more robust citation tracking.
        """

        # Find all [n] style citations in the complete response
        citation_pattern = r'\[(\d+)\]'
        citations = re.findall(citation_pattern, state["response"])

        # Map to source contexts (order-based mapping)
        citation_map = {}
        for idx, result in enumerate(state["search_results"][:10], 1):
            citation_map[str(idx)] = {
                "source_id": result.id,
                "preview": result.content[:200],
                "metadata": result.metadata
            }

        # Store validated citations
        state["citations"] = [
            citation_map.get(c) for c in citations
            if c in citation_map
        ]

        return state
```

**Why Citation System**:

- Provides transparency
- Enables fact-checking
- Builds user trust
- Supports drill-down

**Implementation Note**: The current order-based citation mapping works but has inherent fragility. A more robust future approach would embed unique identifiers in the context itself.

### 6. Session & Memory Management

**Directive**: Maintain session context and user preferences with atomic updates to prevent race conditions.

```python
# Session management:
class SessionManager:
    def __init__(self):
        self.redis = Redis()
        self.firestore = Firestore()

    async def load_session(self, session_id: str, user_id: Optional[str]) -> SessionContext:
        """Load or create session context."""

        # Try to load existing session
        session_key = f"session:{session_id}"
        session_data = await self.redis.get(session_key)

        if session_data:
            session = SessionContext.from_json(session_data)
        else:
            session = SessionContext(
                id=session_id,
                started_at=datetime.now(),
                messages=[]
            )

        # Load user context if authenticated
        if user_id:
            user_doc = await self.firestore.get(f"users/{user_id}")
            if user_doc:
                session.user_context = user_doc.get("preferences_context")

        return session

    async def update_session(self,
                           session_id: str,
                           query: str,
                           response: str,
                           context_used: str):
        """
        Update session with new interaction using atomic Redis operations.

        Uses WATCH/MULTI/EXEC to ensure atomic updates and prevent race conditions.
        """

        session_key = f"session:{session_id}"
        max_retries = 3
        retry_count = 0

        while retry_count < max_retries:
            try:
                # Start Redis transaction with optimistic locking
                pipe = self.redis.pipeline()

                # Watch the session key for changes
                pipe.watch(session_key)

                # Get current session data
                session_data = await pipe.get(session_key)
                session = SessionContext.from_json(session_data) if session_data else SessionContext()

                # Add new message pair
                session.messages.append({
                    "role": "user",
                    "content": query,
                    "timestamp": datetime.now().isoformat()
                })

                session.messages.append({
                    "role": "assistant",
                    "content": response,
                    "context_used": len(context_used),
                    "timestamp": datetime.now().isoformat()
                })

                # Maintain sliding window (last 10 exchanges)
                if len(session.messages) > 20:
                    session.messages = session.messages[-20:]

                # Update session context summary periodically
                if len(session.messages) % 10 == 0:
                    session.context_summary = await self.summarize_session(session.messages)

                # Execute transaction
                pipe.multi()
                pipe.setex(
                    session_key,
                    1800,  # 30 minute TTL
                    session.to_json()
                )

                # Execute and check if successful
                result = await pipe.execute()

                if result:
                    # Transaction successful
                    break

            except WatchError:
                # Key was modified, retry
                retry_count += 1
                if retry_count >= max_retries:
                    raise Exception("Failed to update session after max retries")
                await asyncio.sleep(0.1 * retry_count)  # Exponential backoff

            finally:
                # Always reset the pipeline
                pipe.reset()

    async def summarize_session(self, messages: List[Dict]) -> str:
        """Create summary of conversation for context."""

        conversation = "\n".join([
            f"{m['role']}: {m['content']}"
            for m in messages[-10:]  # Last 5 exchanges
        ])

        prompt = f"""
        Summarize this conversation focusing on:
        - User's interests and preferences
        - Events/venues discussed
        - Key decisions or choices made
        Keep it under 100 words.

        Conversation:
        {conversation}
        """

        return await self.llm.complete(prompt, max_tokens=150)
```

**Why Session Management**:

- Maintains conversation continuity
- Enables personalization
- Supports follow-up questions
- Provides conversation memory
- Prevents race conditions with atomic updates

### 7. Streaming Response Support

**Directive**: Implement SSE streaming for real-time responses with proper separation of concerns.

```python
# Streaming implementation:
class StreamingResponseHandler:
    """
    Handles SSE streaming of responses with proper separation between
    content streaming and post-processing elements (citations, suggestions).
    """

    def __init__(self):
        self.graph_executor = ConversationGraph()

    async def handle_streaming_request(self,
                                      query: str,
                                      session_id: str,
                                      user_id: Optional[str]) -> AsyncGenerator:
        """
        Main entry point for streaming responses.

        Architecture:
        1. Execute graph up to response generation
        2. Stream response chunks as they're generated
        3. Complete graph execution for citations/suggestions
        4. Stream final metadata elements
        """

        # Initialize state
        initial_state = ConversationState(
            query=query,
            session_id=session_id,
            user_id=user_id,
            response_chunks=[]
        )

        # Create custom graph executor that yields during response generation
        async for event in self.stream_graph_execution(initial_state):
            yield event

    async def stream_graph_execution(self, state: ConversationState) -> AsyncGenerator:
        """
        Execute graph with streaming support at response generation.
        """

        # Execute graph up to response generation
        graph = self.graph_executor.build_graph()

        # Custom execution with streaming hook
        async for node_name, node_state in graph.astream(state):
            if node_name == "generate_response":
                # Stream response chunks as they're generated
                async for chunk in self.stream_response_chunks(node_state):
                    yield chunk
            elif node_name == "extract_citations":
                # Send citations after response is complete
                if node_state.get("citations"):
                    event_data = {
                        "type": "citations",
                        "data": node_state["citations"]
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"
            elif node_name == "suggest_follow_ups":
                # Send follow-up suggestions
                if node_state.get("follow_up_suggestions"):
                    event_data = {
                        "type": "suggestions",
                        "data": node_state["follow_up_suggestions"]
                    }
                    yield f"data: {json.dumps(event_data)}\n\n"

        # End stream
        yield "data: [DONE]\n\n"

    async def stream_response_chunks(self, state: ConversationState) -> AsyncGenerator:
        """
        Stream individual response chunks from the state.
        """

        # Stream accumulated chunks
        for chunk in state.get("response_chunks", []):
            event_data = {
                "type": "content",
                "data": chunk
            }
            yield f"data: {json.dumps(event_data)}\n\n"

            # Small delay to simulate streaming
            await asyncio.sleep(0.01)
```

**Why Streaming**:

- Better user experience
- Reduces perceived latency
- Enables progressive rendering
- Supports real-time interactions
- Maintains clean separation between streaming and state management

## Repository Structure for Phase 5

```
de_onderbuik_v3/
│
├── ai/
│   ├── graphs/                 # [EXTEND]
│   │   ├── conversation.py    # [CREATE] Conversation graph
│   │   └── nodes/              # [EXTEND]
│   │       └── conversation_nodes.py # [CREATE] Conv nodes
│   ├── search/                 # [CREATE] Search services
│   │   ├── __init__.py
│   │   ├── hybrid_search.py   # Hybrid search implementation
│   │   ├── query_classifier.py # Query understanding
│   │   └── reranker.py        # Result reranking
│   └── context/                # [CREATE] Context management
│       ├── __init__.py
│       ├── assembler.py        # Context assembly
│       └── compressor.py       # Context compression
│
├── api/                        # [EXTEND]
│   └── routes/
│       ├── chat.py            # [CREATE] Chat endpoints
│       └── search.py          # [CREATE] Search endpoints
│
├── services/                   # [CREATE] Business logic
│   ├── __init__.py
│   ├── session_manager.py     # Session management
│   ├── response_generator.py  # Response generation
│   └── citation_extractor.py  # Citation handling
│
├── streaming/                  # [CREATE] SSE support
│   ├── __init__.py
│   ├── sse_handler.py         # SSE formatting
│   └── response_streamer.py   # Stream management
│
├── tests/
│   ├── unit/                  # [EXTEND]
│   │   └── ai/
│   │       ├── test_hybrid_search.py
│   │       └── test_context_assembly.py
│   └── integration/           # [EXTEND]
│       └── test_conversation_flow.py
│
└── notebooks/                  # [EXTEND]
    └── search_quality.ipynb   # [CREATE] Search testing
```

### File Creation Priority

1. **First Priority (Core Search)**:

   - `ai/search/hybrid_search.py` - Hybrid search logic
   - `ai/search/query_classifier.py` - Query understanding
   - `ai/context/assembler.py` - Context assembly
   - `ai/graphs/conversation.py` - Conversation graph

2. **Second Priority (Response Generation)**:

   - `services/response_generator.py` - Response logic
   - `services/session_manager.py` - Session handling with atomic updates
   - `streaming/sse_handler.py` - Streaming support
   - `api/routes/chat.py` - Chat endpoint

3. **Third Priority (Enhancement)**:
   - `ai/search/reranker.py` - Result reranking
   - `services/citation_extractor.py` - Citations
   - `ai/context/compressor.py` - Compression
   - `tests/integration/test_conversation_flow.py` - E2E tests

## Implementation Checklist

1. **Search Implementation**

   - [ ] Hybrid search with filters
   - [ ] Query classification with follow-up detection
   - [ ] Result merging with score normalization
   - [ ] Reranking logic

2. **Context Management**

   - [ ] Context assembly
   - [ ] Token management
   - [ ] Context compression with defined strategy
   - [ ] History handling with compression logic

3. **Conversation Flow**

   - [ ] Graph construction
   - [ ] State management with streaming support
   - [ ] Response generation with accumulation
   - [ ] Citation extraction from complete response

4. **Streaming & Sessions**
   - [ ] SSE implementation with proper separation
   - [ ] Session persistence with atomic updates
   - [ ] Memory management
   - [ ] Follow-up suggestions

## Testing Requirements

```python
# Test scenarios:
- Semantic search accuracy > 80%
- Filter extraction precision > 90%
- Context under token limit 100%
- Response relevance > 85%
- Citation accuracy 100%
- Session continuity maintained
- Streaming works smoothly
- Atomic session updates verified
- Race condition handling tested
```

## Common Pitfalls to Avoid

1. **Don't exceed context window** - Always check token counts
2. **Don't lose session context** - Use atomic operations
3. **Don't skip citation validation** - Verify all references
4. **Don't block on streaming** - Use async generators properly
5. **Don't ignore query intent** - Classification and follow-up detection matter
6. **Don't assume citation order stability** - Plan for future improvements

## Success Criteria

- ✅ Hybrid search returns relevant results with normalized scores
- ✅ Responses are accurate and cited
- ✅ Context assembly stays under limits with proper compression
- ✅ Sessions maintain continuity with atomic updates
- ✅ Streaming responses work smoothly with proper separation
- ✅ Follow-up questions handled well
- ✅ < 2s time to first token
- ✅ Race conditions prevented in session updates

## Next Phase Dependencies

Phase 6 will require:

- Working conversation flow
- Search system operational with score normalization
- Session management working with atomic operations
- Response generation stable with streaming support

Ensure conversation quality meets standards before proceeding to Phase 6.
