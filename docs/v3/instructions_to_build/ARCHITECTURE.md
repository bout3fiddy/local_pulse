## De Onderbuik v3 — Context-First Architecture

### Core Philosophy

The system combines **context-first storage** with **precise metadata extraction** for the best of both worlds:

1. **Rich Context Documents**: All entities are stored as natural language narratives that LLMs can directly consume
2. **Structured Metadata**: Critical filterable fields (dates, cities, venues) are extracted via LangExtract for precise querying
3. **Hybrid Retrieval**: Semantic search on contexts combined with metadata filtering for accurate results

This hybrid approach maintains the flexibility of context-first while ensuring reliability for precise queries.

### High-Level System Architecture

```mermaid
flowchart LR
  U[User] -->|Image/Text| W[Web Service\n(HTMX/Static)]
  W -->|API Calls| A[API Service\n(FastAPI)]
  W -->|SSE Stream| U
  A --> G1[Ingestion Graph\n(LangGraph)]
  A --> G2[Conversation Graph\n(LangGraph)]
  A --> Q[Job Queue\n(Cloud Tasks)]
  Q --> BW[Background Workers]
  BW --> ES[Enrichment Subgraph]

  G1 --> LE[LangExtract\n(Metadata Extraction)]
  G1 --> CD[(Context Store)]
  G2 --> CD
  ES --> CD
  LE --> FS[(Firestore\nStructured Metadata)]

  CD --> FS
  CD --> VDB[(Vector DB\nContext + Embeddings)]

  A --> C[(Redis Cache)]
  G1 --> OR[(OpenRouter Models)]
  G2 --> OR
  ES --> OR
  ES --> TV[(Tavily)]

  subgraph Railway Services
    W
    A
    BW
  end

  subgraph Context Storage
    CD
    FS
    VDB
  end
```

### Context Document Architecture

```mermaid
flowchart TD
  subgraph Context Document
    ID[Document ID]
    CT[Context Text\nRich natural language]
    EMB[Embeddings\n768-dim vector]
    META[Minimal Metadata\nTimestamp, Source, City]
  end

  subgraph Example Context
    EX["`**Event Context Example:**
    Electronic music event at Paradiso Amsterdam
    Date: March 15, 2024, 22:00-04:00
    Artists: Nils Frahm (German composer, 2.5M Spotify listeners)
    Venue: Historic church converted to music venue, capacity 1500
    Tickets: €35 early bird, €45 door
    Style: Ambient electronic, live piano, visual projections
    Previous shows sold out, known for intimate atmosphere
    Artist gives masterclasses, has Berlin studio
    Venue URL: paradiso.nl`"]
  end
```

### Ingestion Graph — Hybrid Context & Metadata Generation

```mermaid
flowchart TD
  A[Validate single poster] --> B[Compute pHash]
  B --> C{Exact dup?}
  C -- Yes --> R1[Fetch context\nReturn enriched response]
  C -- No --> PAR{Parallel Processing}

  PAR --> D1[Generate narrative context\n(OpenRouter LLM)]
  PAR --> D2[Extract structured metadata\n(LangExtract)]

  D1 --> E[Compute context similarity]
  E --> F{Similar context\nexists?}
  F -- Yes --> R2[Merge contexts\nReturn enriched]
  F -- No --> G[Process Results]

  D2 --> G
  G --> H[Store narrative context]
  H --> I[Generate embeddings]
  I --> J[Store in Vector DB]
  J --> K[Store metadata in Firestore]
  K --> L[Queue enrichment job]
  L --> M[Return initial response]

  subgraph Parallel Extraction
    D1 --> CG["`**Narrative Generation:**
    'Electronic music showcase at Paradiso
    featuring ambient and experimental sounds...'
    Rich, descriptive, LLM-friendly`"]

    D2 --> SE["`**Metadata Extraction:**
    {city: 'Amsterdam', date: '2024-03-15',
     venue: 'Paradiso', artists: ['Nils Frahm'],
     price_min: 35, price_max: 45}
    Structured, grounded, filterable`"]
  end
```

### Enrichment Subgraph — Context Enhancement

```mermaid
flowchart TD
  S1[Load initial context] --> S2[Search for entity mentions]
  S2 --> S3[Check context cache]
  S3 --> C1{Cached enrichment?}
  C1 -- Yes --> S8[Use cached context]
  C1 -- No --> S4[Tavily search entities]
  S4 --> S5[LLM synthesize findings]
  S5 --> S6[Append to context]
  S6 --> S7[Update embeddings]
  S7 --> S8
  S8 --> S9[Store enhanced context]

  subgraph Context Enhancement
    S5 --> CE["`Append findings naturally:
    'Additional information: The artist
    recently released album X, known for
    collaborations with Y...'`"]
  end
```

### Conversation Graph — Context Retrieval & Response

```mermaid
flowchart TD
  Q1[User query] --> Q2[Generate query embedding]
  Q2 --> Q3[Semantic search contexts]
  Q3 --> Q4[Load user/session context]
  Q4 --> MB{Context > 40%\nwindow?}
  MB -- Yes --> MC[Summarize contexts]
  MB -- No --> Q5[Combine contexts]
  MC --> Q5
  Q5 --> Q6[LLM generate response]
  Q6 --> Q7[Stream response]
  Q7 --> Q8[Update session context]

  subgraph Context Assembly
    Q5 --> CA["`User context + Session context +
    Retrieved entity contexts =
    Complete context for response`"]
  end
```

### Data Storage Model

```mermaid
classDiagram
  class ContextDocument {
    id: string
    content: text
    embeddings: vector
    created_at: timestamp
    updated_at: timestamp
    source_type: string
    source_refs: array
  }

  class MetadataIndex {
    doc_id: string
    phash: string
    city: string
    venue_name: string
    event_date: datetime
    artist_names: array
    price_min: float
    price_max: float
    extraction_confidence: float
    processing_status: string
    enrichment_level: float
    source_groundings: json
  }

  class UserContext {
    user_id: string
    session_contexts: array
    user_summary: text
    preferences: text
  }

  class CacheEntry {
    key: string
    context: text
    embeddings: vector
    expires_at: timestamp
  }

  ContextDocument --> MetadataIndex : indexed_by
  ContextDocument --> VectorDB : stored_in
  UserContext --> ContextDocument : references
  CacheEntry --> ContextDocument : caches
```

### Hybrid Storage Implementation

```mermaid
flowchart TD
  subgraph Write Path
    W1[New Content] --> W2[Parallel Processing]
    W2 --> W3A[Generate Context Text]
    W2 --> W3B[Extract Metadata\n(LangExtract)]
    W3A --> W4[Create Embeddings]
    W4 --> W5[Store in Vector DB]
    W3B --> W6[Store in Firestore]
    W5 --> W7[Link Context & Metadata]
    W6 --> W7
  end

  subgraph Read Path
    R1[Query] --> R2{Query Type?}
    R2 -->|Semantic| R3A[Embedding Search]
    R2 -->|Precise| R3B[Metadata Filter]
    R2 -->|Hybrid| R3C[Combined Search]
    R3A --> R4[Retrieve Contexts]
    R3B --> R4
    R3C --> R4
    R4 --> R5[Rank by Relevance]
    R5 --> R6[Return Top K]
  end

  subgraph Storage Strategy
    SS["`**Context (Vector DB):**
    - Natural language narratives
    - Semantic searchable
    - LLM-optimized format

    **Metadata (Firestore):**
    - Structured fields from LangExtract
    - Precise filtering
    - Source grounding included`"]
  end
```

### Async Processing Architecture

```mermaid
flowchart TD
  A[API Request] --> AF[Async Function]
  AF --> CS[Context Store]
  CS --> VP[Vector Provider\n(Pinecone/Weaviate)]
  VP --> RT[Retry Logic]
  RT --> VDB[(Vector Database)]

  RT --> CB{Circuit Open?}
  CB -- Yes --> FC[Use Cached Context]
  CB -- No --> VDB

  VDB --> R[Context Documents]
  R --> AF

  subgraph Connection Management
    VP --> CM[Connection Monitor]
    CM --> HB[Health Checks]
    HB --> VP
  end
```

### Multi-Tier Caching

```mermaid
flowchart TD
  R[Request] --> L1[L1: Memory Cache\nFull contexts]
  L1 --> H1{Hit?}
  H1 -- No --> L2[L2: Redis Cache\nContext + Embeddings]
  L2 --> H2{Hit?}
  H2 -- No --> L3[L3: Vector DB\nPrimary Storage]

  H1 -- Yes --> RES[Return Context]
  H2 -- Yes --> P1[Promote to L1]
  P1 --> RES
  L3 --> P2[Promote to L1+L2]
  P2 --> RES
```

### Cross-Cutting Concerns

#### Context Quality

- **Completeness**: Each context should be self-contained
- **Readability**: Natural language, not technical jargon
- **Versioning**: Track context evolution over time
- **Merging**: Combine duplicate entity contexts intelligently

#### Search Strategy

- **Semantic Search**: Primary retrieval mechanism
- **Metadata Filtering**: City, date range filters
- **Relevance Ranking**: Cosine similarity + recency
- **Context Assembly**: Combine multiple contexts coherently

#### Performance

- **Embedding Caching**: Reuse computed embeddings
- **Context Compression**: Summarize old contexts
- **Batch Processing**: Vectorize multiple contexts together
- **Lazy Loading**: Fetch full context only when needed

### Example Context Documents

#### Event Context

```text
Electronic music showcase at Paradiso Amsterdam on March 15, 2024.
The event runs from 22:00 to 04:00 featuring German composer and pianist
Nils Frahm. Known for blending classical piano with electronic elements,
Frahm has 2.5 million monthly Spotify listeners and regularly sells out
venues across Europe.

The venue is a converted church that has become Amsterdam's premier
music venue with a capacity of 1500. The intimate atmosphere and
exceptional acoustics make it perfect for Frahm's emotional performances.

Tickets are €35 for early bird and €45 at the door. The event includes
live visual projections synchronized with the music. Previous shows by
this artist at this venue have sold out weeks in advance.

Additional context: The artist also conducts masterclasses and has a
custom-built studio in Berlin where he designs unique instruments.
```

#### Venue Context

```text
Paradiso Amsterdam is a historic music venue located at Weteringschans 6.
Originally built as a church in 1879, it was converted to a cultural
center in 1968 and has since hosted legendary performances by Pink Floyd,
The Rolling Stones, and Prince.

The venue features two halls: the Main Hall (capacity 1500) with its
iconic church architecture and balconies, and the Small Hall (capacity 250)
for intimate performances. Known for exceptional acoustics and a
progressive booking policy supporting both emerging and established artists.

Open most nights with events ranging from rock concerts to electronic
dance nights. The venue also hosts talks, film screenings, and art
exhibitions. Full bar service available. Age restrictions vary by event.

Website: paradiso.nl
Instagram: @paradiso_amsterdam
Contact: info@paradiso.nl
```

### State Management

```mermaid
stateDiagram-v2
  [*] --> ContextGeneration: Content received
  ContextGeneration --> Embedding: Initial context created
  Embedding --> Stored: Vectors computed
  Stored --> Enriching: Background job queued
  Enriching --> EnhancedContext: Additional info found
  EnhancedContext --> Updated: Context appended
  Updated --> [*]: Ready for queries

  ContextGeneration --> Duplicate: Similar context exists
  Duplicate --> ContextMerge: Combine information
  ContextMerge --> Updated
```

### Deployment with Context Store

```mermaid
flowchart LR
  subgraph Railway
    WS[Web Service\n:3000]
    AS[API Service\n:8000]
    BS[Background Service\n:8001]
  end

  subgraph External
    R[(Redis\nContext Cache)]
    VDB[(Pinecone/Weaviate\nContext Store)]
    FS[(Firestore\nMetadata Only)]
    CT[Cloud Tasks]
  end

  WS --> AS
  AS --> R
  AS --> VDB
  AS --> FS
  AS --> CT
  CT --> BS
  BS --> VDB
  BS --> FS
  BS --> R

  D[deonderbuik.nl] --> CF[Cloudflare]
  CF --> WS
```

### Context Lifecycle

1. **Generation**: Convert any input to natural language context
2. **Storage**: Save context + embeddings in vector DB
3. **Enhancement**: Progressively add information via enrichment
4. **Retrieval**: Semantic search for relevant contexts
5. **Assembly**: Combine contexts for LLM consumption
6. **Response**: LLM uses context to generate answer
7. **Evolution**: Contexts updated with new information over time
