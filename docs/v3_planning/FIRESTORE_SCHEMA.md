## Firestore Schema — De Onderbuik v3 (Context-First Architecture)

### Philosophy Change

Firestore is no longer the primary data store for structured event data. Instead, it serves as:

1. **Full content storage** for contexts (no size limits like vector DBs have)
2. **Minimal metadata** for operational needs (processing status, timestamps)
3. **User/session management** for authentication and memory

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

Operational metadata for context documents.

```javascript
{
  doc_id: "uuid",
  phash: "abc123",  // For image deduplication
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

❌ `venue` collection with structured fields  
❌ `entity` collection with types and categories  
❌ `event_metadata` with complex references  
❌ `raw_data` with extracted JSON fields

All of this information now lives in **natural language contexts** stored in the vector database.

### Indexing Strategy

Since we're not doing complex queries on structured data, indexes are minimal:

- `context_metadata`: Index on `processing_status` for job processing
- `enrichment_jobs`: Composite index on `status + created_at` for job queue
- `sessions`: Index on `user_id + last_activity` for session retrieval
- `cost_logs`: Index on `created_at` for cost reporting

### Query Patterns

**Old way** (structured):

```javascript
db.collection("events")
  .where("venue.city", "==", "Amsterdam")
  .where("date", ">=", startDate)
  .orderBy("date");
```

**New way** (semantic):

```python
# Query is natural language
query = "Electronic music events in Amsterdam this weekend"

# Convert to embedding
embedding = generate_embedding(query)

# Search in vector DB (not Firestore!)
contexts = vector_db.search(
    vector=embedding,
    filter={"cities": ["Amsterdam"]},  # Optional metadata hints
    top_k=10
)
```

### Migration Notes

For existing data:

1. Read structured documents from old collections
2. Convert to natural language using LLM
3. Generate embeddings
4. Store in vector DB
5. Keep only operational metadata in Firestore

Example migration:

```python
# Old structure
old_event = {
    "name": "Techno Night",
    "venue": {"name": "Paradiso", "city": "Amsterdam"},
    "date": "2024-03-15T22:00:00",
    "artists": ["DJ Koze", "Motor City Drum Ensemble"]
}

# Convert to context
context = """
Techno Night at Paradiso Amsterdam on March 15, 2024 at 10 PM.
Features DJ Koze and Motor City Drum Ensemble. Paradiso is a
converted church venue known for its exceptional acoustics.
"""

# Store context in vector DB, minimal metadata in Firestore
```

### Benefits of This Approach

1. **No schema migrations ever** - Just append to context text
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
