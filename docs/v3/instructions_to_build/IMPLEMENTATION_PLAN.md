## De Onderbuik v3 – Context-First Implementation Plan

### Core Paradigm: Hybrid Context-First Architecture

Combining the flexibility of natural language contexts with the precision of structured metadata:

1. **Rich Contexts**: Natural language narratives stored in vector DB for semantic search
2. **Structured Metadata**: Critical fields extracted via LangExtract for precise filtering
3. **Source Grounding**: Every extracted field traced back to its source in the original content
4. **Best of Both Worlds**: LLMs consume contexts directly while filters work on reliable metadata

### Implementation Steps

#### Step 1: Foundation

- Set up Pinecone vector database (768-dim embeddings)
- Configure OpenRouter for LLM + embeddings
- Configure LangExtract for metadata extraction
- Initialize Firestore for full-text + structured metadata storage
- Create ContextDocument model (id, content, embeddings)
- Create MetadataIndex model (extracted fields + groundings)

#### Step 2: Hybrid Context & Metadata Generation

- Build narrative generator for poster → natural language descriptions
- Integrate LangExtract for parallel metadata extraction
- Define extraction schema (dates, venues, artists, prices)
- Generate embeddings for narrative contexts
- Store contexts in vector DB
- Store extracted metadata in Firestore with source groundings

#### Step 3: Ingestion Graph with Parallel Processing

- Run parallel extraction:
  - Generate narrative context (LLM)
  - Extract structured metadata (LangExtract)
- Check for duplicates via embedding similarity
- Store narrative in vector DB
- Store metadata in Firestore with groundings
- Link context and metadata via doc_id
- Queue enrichment job

#### Step 4: Enrichment Pipeline

- Background workers fetch contexts
- Use Tavily to research mentioned entities
- Append findings to context (keep natural language)
- Update embeddings and store

#### Step 5: Conversation Graph with Hybrid Search

- Parse user query for filters
- If precise filters needed:
  - Query Firestore metadata
  - Constrain vector search to matching IDs
- Else:
  - Pure semantic search on embeddings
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

- Rigid JSON schemas with manual parsing
- Fixed entity types and categories
- Complex relational Firestore collections
- Brittle field extraction
- Complex schema management
- Legacy collections (events, venues, artists)

**In:**

- Natural language contexts for semantic search
- LangExtract for reliable metadata extraction
- Source grounding for transparency
- Hybrid search (semantic + filters)
- Flexible content that evolves
- Append-only enrichment

### Key Principles

1. **Context-first, metadata-assisted**: Store rich narratives for LLMs, extract metadata for filters

2. **Parallel processing**: Generate context and extract metadata simultaneously

3. **Source grounding**: Know exactly where each piece of information came from

4. **Hybrid search**: Combine semantic understanding with precise filtering

5. **No manual parsing**: LangExtract handles structured extraction reliably

6. **Enhance by appending**: Add new information to existing context, never restructure

7. **Embrace flexibility**: New entity types just need updated extraction schema

### Success Criteria

✅ Any poster → narrative context + structured metadata  
✅ Semantic search finds conceptually relevant contexts  
✅ Precise filters work reliably (city, date, price)  
✅ Source grounding shows where data came from  
✅ Enrichment enhances contexts over time  
✅ No manual JSON parsing (LangExtract handles it)  
✅ New entity types only need schema update  
✅ < 2s response time  
✅ < 40% context window usage  
✅ > 90% extraction accuracy

### Timeline

Day 1: Vector DB + Firestore setup  
Day 2: LangExtract integration + schema definition  
Day 3: Parallel context/metadata generation  
Day 4: Hybrid search implementation  
Day 5: Conversation with filtered retrieval  
Day 6: Background enrichment + system testing  
Day 7: Final testing, optimization, and deployment
