## Firestore Schema — De Onderbuik v3 (Context-First Architecture)

### Philosophy Change

Firestore now serves a hybrid role in our context-first architecture:

1. **Full content storage** for contexts (no size limits like vector DBs have)
2. **Structured metadata** extracted by LangExtract for precise filtering
3. **Operational metadata** for processing status and tracking
4. **User/session management** for authentication and memory
5. **Source grounding** from LangExtract to trace information origins

### Collections

#### `context_contents`

Stores full context text that exceeds vector DB metadata limits.

```javascript
{
  id: "uuid",
  content: "Full natural language context...", // No size limit
  created_at: timestamp,
  updated_at: timestamp
}
```

#### `context_metadata`

Structured metadata extracted by LangExtract + operational data.

```javascript
{
  doc_id: "uuid",
  phash: "abc123",  // For image deduplication

  // Extracted by LangExtract
  city: "Amsterdam",
  venue_name: "Paradiso",
  event_date: "2024-03-15T22:00:00",
  artist_names: ["DJ Koze", "Motor City Drum Ensemble"],
  price_min: 35.0,
  price_max: 45.0,
  event_type: "electronic_music",

  // Source grounding from LangExtract
  extraction_groundings: {
    "city": {"source": "line 3, chars 15-24", "confidence": 0.95},
    "venue_name": {"source": "line 3, chars 28-36", "confidence": 0.98},
    "event_date": {"source": "line 1, chars 5-15", "confidence": 0.92}
  },
  extraction_confidence: 0.93,  // Overall confidence

  // Operational metadata
  processing_status: "pending|enriched|failed",
  enrichment_count: 0,  // Times enriched
  source_type: "poster|scrape|manual",
  created_at: timestamp,
  last_enriched: timestamp
}
```

#### `users`

User profiles for authentication.

```javascript
{
  uid: "firebase_uid",
  email: "user@example.com",
  created_at: timestamp,
  preferences_context: "User prefers electronic music..." // Natural language!
}
```

#### `sessions`

Active user sessions.

```javascript
{
  session_id: "uuid",
  user_id: "uid",
  started_at: timestamp,
  last_activity: timestamp,
  session_context: "In this conversation, user asked about..." // Natural language!
}
```

#### `enrichment_jobs`

Background job tracking.

```javascript
{
  job_id: "uuid",
  context_id: "uuid",
  status: "pending|processing|completed|failed",
  created_at: timestamp,
  completed_at: timestamp,
  error: "error message if failed",
  retry_count: 0
}
```

#### `cost_logs`

Track API costs.

```javascript
{
  request_id: "uuid",
  user_id: "uid",
  provider: "openrouter|tavily|pinecone",
  operation: "embed|complete|search",
  cost: 0.0023,
  tokens: 150,
  created_at: timestamp
}
```

### What's NOT in Firestore Anymore

❌ `venue` collection as separate entities  
❌ `entity` collection with rigid types  
❌ `event_metadata` with complex relational references  
❌ `raw_data` with unprocessed JSON  
❌ Legacy v2 collections (`events`, `artists`, `venues`)

This information now lives in:

- **Natural language contexts** in the vector database (for semantic search)
- **Extracted metadata** in Firestore (for precise filtering via LangExtract)

### Indexing Strategy

Indexes support both metadata filtering and operational queries:

- `context_metadata`:
  - Composite index on `city + event_date` for location/time queries
  - Index on `venue_name` for venue-specific searches
  - Array index on `artist_names` for artist lookups
  - Index on `processing_status` for job processing
  - Range index on `price_min, price_max` for price filtering
- `enrichment_jobs`: Composite index on `status + created_at` for job queue
- `sessions`: Index on `user_id + last_activity` for session retrieval
- `cost_logs`: Index on `created_at` for cost reporting

### Query Patterns

**Old way** (rigid structured queries):

```javascript
db.collection("events")
  .where("venue.city", "==", "Amsterdam")
  .where("date", ">=", startDate)
  .orderBy("date");
```

**New hybrid way** (semantic + precise filtering):

```python
# For semantic queries
query = "intimate jazz venues with good acoustics"
embedding = generate_embedding(query)
contexts = vector_db.search(vector=embedding, top_k=10)

# For precise filtering (using LangExtract metadata)
from firestore import query_metadata

# Get events in Amsterdam this weekend
event_ids = query_metadata(
    city="Amsterdam",
    date_range=("2024-03-15", "2024-03-17"),
    price_max=50
)

# Then fetch contexts for these IDs
contexts = vector_db.get_by_ids(event_ids)

# Or combine both: semantic search with metadata constraints
contexts = hybrid_search(
    semantic_query="electronic music",
    filters={
        "city": "Amsterdam",
        "date": "2024-03-15",
        "venue_name": "Paradiso"
    }
)
```

### Data Structure Examples

Here's how event data is structured in the new hybrid approach:

```python
# Natural language context (stored in vector DB)
context = """
Techno Night at Paradiso Amsterdam on March 15, 2024 at 10 PM.
Features DJ Koze and Motor City Drum Ensemble. Paradiso is a
converted church venue known for its exceptional acoustics.
Early bird tickets €35, door price €45.
"""

# Structured metadata extracted using LangExtract
metadata = {
    "city": "Amsterdam",
    "venue_name": "Paradiso",
    "event_date": "2024-03-15T22:00:00",
    "artist_names": ["DJ Koze", "Motor City Drum Ensemble"],
    "price_min": 35,
    "price_max": 45,
    "extraction_groundings": {
        "city": {"source": "line 1, chars 28-37", "confidence": 0.96},
        "venue_name": {"source": "line 1, chars 18-26", "confidence": 0.98}
    }
}

# Storage approach
await vector_db.store(doc_id, context, embeddings)
await firestore.store_metadata(doc_id, metadata)
```

### Benefits of This Approach

1. **No schema changes needed** - Just append to context text
2. **Infinite flexibility** - Any new field just becomes part of the narrative
3. **Natural for LLMs** - No JSON parsing needed
4. **Semantic search** - Find by meaning, not exact field matches
5. **Simpler codebase** - No complex schema validation

### Data Retention

- `context_contents`: Keep indefinitely (source of truth)
- `context_metadata`: Archive after 1 year
- `enrichment_jobs`: Delete completed after 30 days
- `sessions`: Delete inactive after 30 days
- `cost_logs`: Archive to BigQuery after 90 days
