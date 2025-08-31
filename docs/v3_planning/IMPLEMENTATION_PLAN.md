## De Onderbuik v3 – Context-First Implementation Plan

### Core Paradigm: Everything is Context

All data is stored as natural language contexts that LLMs can directly interpret. No JSON schemas, no structured fields, just rich descriptive text with vector embeddings for semantic search.

### Implementation Steps

#### Step 1: Foundation

- Set up Pinecone vector database (768-dim embeddings)
- Configure OpenRouter for LLM + embeddings
- Initialize Firestore for full-text storage only
- Create ContextDocument model (id, content, embeddings, minimal metadata)

#### Step 2: Context Generation

- Build tool to convert poster images → natural language descriptions
- Generate embeddings for all contexts
- Store in vector DB with minimal metadata hints

#### Step 3: Ingestion Graph

- Extract context from poster (natural language)
- Check for duplicates via embedding similarity
- Store new contexts in vector DB
- Queue enrichment job

#### Step 4: Enrichment Pipeline

- Background workers fetch contexts
- Use Tavily to research mentioned entities
- Append findings to context (keep natural language)
- Update embeddings and store

#### Step 5: Conversation Graph

- Embed user query
- Semantic search for relevant contexts
- Assemble contexts (user, session, retrieved)
- Generate response using full context
- Stream via SSE

#### Step 6: Caching

- L1: Memory cache for hot contexts
- L2: Redis for recent queries
- L3: Vector DB as source of truth

#### Step 7: Web Interface

- HTMX for lightweight UI
- SSE for streaming responses
- Simple upload → context → chat flow

#### Step 8: Deployment

- Three Railway services (Web, API, Background)
- Pinecone for vectors
- Firestore for full content
- Redis for caching

### What Changes from v2

**Out:**

- JSON schemas and field validation
- Entity types and categories
- Structured Firestore collections
- SQL-like queries
- Schema migrations

**In:**

- Natural language contexts
- Semantic vector search
- Flexible content that evolves
- No parsing or validation
- Append-only enrichment

### Key Principles

1. **Store context, not data**: "This is an electronic music event at Paradiso..." not `{"type": "event", "venue_id": "123"}`

2. **Search by meaning**: Find "intimate jazz venues" not WHERE type='venue' AND genre='jazz'

3. **Enhance by appending**: Add new information to existing context, never restructure

4. **Let LLMs interpret**: No parsing - feed context directly to models

5. **Embrace flexibility**: New entity types work without code changes

### Success Criteria

✅ Any poster → natural language context  
✅ Semantic search finds relevant contexts  
✅ Enrichment enhances contexts over time  
✅ No JSON parsing anywhere  
✅ New entity types need no code changes  
✅ < 2s response time  
✅ < 40% context window usage

### Timeline

Day 1-2: Vector DB + embedding pipeline  
Day 3: Context generation from posters  
Day 4: Semantic search + retrieval  
Day 5: Conversation with context assembly  
Day 6: Background enrichment  
Day 7: Testing and deployment
