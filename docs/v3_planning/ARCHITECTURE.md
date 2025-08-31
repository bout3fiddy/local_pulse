## De Onderbuik v3 — Context-First Architecture

### Core Philosophy

The system stores **context about entities** as rich, LLM-readable text strings rather than structured JSON. Each entity (event, venue, artist, etc.) is represented as a comprehensive context document that LLMs can naturally interpret and use to formulate responses.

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

  G1 --> CD[(Context Store)]
  G2 --> CD
  ES --> CD

  CD --> FS[(Firestore\nMetadata)]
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

### Ingestion Graph — Context Generation

```mermaid
flowchart TD
  A[Validate single poster] --> B[Compute pHash]
  B --> C{Exact dup?}
  C -- Yes --> R1[Fetch context\nReturn enriched response]
  C -- No --> D[Generate initial context\n(Gemini 2.5 Flash Lite)]
  D --> E[Compute context similarity]
  E --> F{Similar context\nexists?}
  F -- Yes --> R2[Merge contexts\nReturn enriched]
  F -- No --> G[Extract poster image\n(Gemini 2.5 Image Preview)]
  G --> H[Store initial context]
  H --> I[Generate embeddings]
  I --> J[Store in Vector DB]
  J --> K[Queue enrichment job]
  K --> L[Return initial context]

  subgraph Context Generation
    D --> CG["`Natural language extraction:
    'This is an electronic music event...'
    NOT structured JSON`"]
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
    city_mentions: array
    date_mentions: array
    processing_status: string
    enrichment_level: float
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

### Context Store Implementation

```mermaid
flowchart TD
  subgraph Write Path
    W1[New Content] --> W2[Generate Context Text]
    W2 --> W3[Create Embeddings]
    W3 --> W4[Store in Vector DB]
    W4 --> W5[Index Metadata]
  end

  subgraph Read Path
    R1[Query] --> R2[Embedding Search]
    R2 --> R3[Retrieve Contexts]
    R3 --> R4[Rank by Relevance]
    R4 --> R5[Return Top K]
  end

  subgraph Context Format
    CF["`Each context is a narrative:
    - Natural language description
    - All relevant details inline
    - No JSON parsing needed
    - LLM-optimized format`"]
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
