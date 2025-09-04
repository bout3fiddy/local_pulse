# ChromaDB Data Model & Collections Design

**Date**: December 2024  
**Purpose**: Complete data architecture for ChromaDB migration showing all collections and data types needed

---

## Current Data Storage Analysis

### Where Data Lives Now

| Data Type              | Current Storage                     | Persistence | TTL      | ChromaDB Migration             |
| ---------------------- | ----------------------------------- | ----------- | -------- | ------------------------------ |
| **Events**             | Firestore + Pinecone                | Permanent   | None     | → events collection            |
| **Session Context**    | Redis only                          | Temporary   | 30 min   | → sessions collection          |
| **User Conversations** | Redis (in sessions)                 | Temporary   | 30 min   | → conversations collection     |
| **Cache**              | L1 Memory + L2 Redis + L3 Firestore | Mixed       | Variable | → response_cache collection    |
| **Enrichment Results** | Never stored (broken)               | N/A         | N/A      | → events collection (metadata) |
| **User Preferences**   | NOT STORED                          | None        | N/A      | → users collection             |
| **Analytics**          | NOT TRACKED                         | None        | N/A      | → analytics collection         |
| **Organizer Data**     | Redis (temporary)                   | Temporary   | 24h      | → organizers collection        |

**Critical Finding**: User context and conversation history are **ONLY in Redis** and get deleted after 30 minutes!

---

## ChromaDB Collections Architecture

### Collection 1: `events` (Primary Data)

**Purpose**: Store all event information with semantic search capabilities

```python
{
    # Document ID: event_id (UUID)

    # Vector (embedding)
    "embedding": [...],  # 768-dim from English narrative

    # Document (searchable text)
    "document": "Late night jazz sessions at Paradiso featuring...",

    # Metadata (structured filters)
    "metadata": {
        # Core Event Data
        "event_name": "Late Night Jazz Sessions",
        "date": "2024-03-22",
        "time": "21:30",
        "end_time": "02:00",

        # Venue Information
        "venue_name": "Paradiso",
        "venue_city": "Amsterdam",
        "venue_address": "Weteringschans 6-8",
        "venue_capacity": 1500,
        "venue_type": ["music_venue", "church", "historic"],

        # Pricing
        "price_min": 22,
        "price_max": 27,
        "price_currency": "EUR",
        "price_tiers": {
            "early_bird": 18,
            "advance": 22,
            "door": 27,
            "student": 15
        },

        # Artists/Performers
        "artists": ["Artvark Saxophone Quartet"],
        "genres": ["jazz", "experimental", "funk"],

        # Enrichment Data
        "enriched": true,
        "enrichment_sources": ["google_kg", "places", "tavily"],
        "artist_awards": ["BMW Welt Jazz Award 2019"],
        "venue_rating": 4.6,
        "venue_reviews_count": 1250,

        # Accessibility
        "wheelchair_accessible": true,
        "parking": "street_until_23:00",

        # Packages/Extras
        "has_dinner_package": true,
        "dinner_package_price": 55,

        # Metadata
        "created_at": "2024-01-15T10:30:00Z",
        "updated_at": "2024-01-16T14:20:00Z",
        "created_by": "organizer_123",
        "ingestion_method": "poster_upload",
        "language_detected": "nl",
        "confidence_score": 0.95
    }
}
```

### Collection 2: `users` (User Profiles - NEW)

**Purpose**: Persistent user preferences and history

```python
{
    # Document ID: user_id (UUID or auth provider ID)

    # No vector needed (not for semantic search)

    # Document
    "document": "",  # Empty or user bio if provided

    # Metadata
    "metadata": {
        # Profile
        "user_id": "user_abc123",
        "email": "user@example.com",  # If provided
        "display_name": "Jazz Lover",

        # Preferences
        "preferred_language": "nl",
        "preferred_cities": ["Amsterdam", "Utrecht"],
        "favorite_genres": ["jazz", "electronic"],
        "price_range": {"min": 0, "max": 50},

        # Behavior
        "search_history": [
            {"query": "jazz tonight", "timestamp": "..."},
            {"query": "techno utrecht", "timestamp": "..."}
        ],
        "events_viewed": ["event_123", "event_456"],
        "events_attended": [],  # If tracking

        # Settings
        "notifications_enabled": false,
        "newsletter_subscribed": false,

        # Account
        "created_at": "2024-01-01T00:00:00Z",
        "last_active": "2024-01-15T10:30:00Z",
        "total_searches": 42,
        "account_type": "free",  # or "organizer"
    }
}
```

### Collection 3: `sessions` (Active Sessions)

**Purpose**: Track active user sessions and context

```python
{
    # Document ID: session_id (UUID)

    # No vector needed

    # Document
    "document": "",  # Empty

    # Metadata
    "metadata": {
        # Session Info
        "session_id": "sess_xyz789",
        "user_id": "user_abc123",  # If authenticated
        "session_type": "seeker",  # or "organizer"

        # State
        "state": "active",
        "created_at": "2024-01-15T10:00:00Z",
        "expires_at": "2024-01-15T10:30:00Z",
        "last_activity": "2024-01-15T10:15:00Z",

        # Context
        "detected_language": "nl",
        "current_query": "jazz in amsterdam",
        "query_count": 3,
        "events_shown": ["event_123", "event_456"],

        # For Organizers
        "event_id": "event_being_edited",
        "organizer_id": "org_123",

        # Cost Tracking
        "total_cost_usd": 0.0025,
        "remaining_budget_usd": 9.9975
    }
}
```

### Collection 4: `conversations` (Chat History - NEW)

**Purpose**: Persistent conversation storage for context

```python
{
    # Document ID: conversation_id (UUID)

    # Vector (optional - could embed full conversation)
    "embedding": [...],  # Optional: embed conversation for similarity search

    # Document (full conversation text)
    "document": "User: jazz tonight\nAssistant: Here are jazz events...\nUser: what about tomorrow?",

    # Metadata
    "metadata": {
        # Links
        "conversation_id": "conv_abc123",
        "session_id": "sess_xyz789",
        "user_id": "user_abc123",

        # Messages (structured)
        "messages": [
            {
                "role": "user",
                "content": "jazz tonight in amsterdam",
                "timestamp": "2024-01-15T10:00:00Z",
                "language": "en"
            },
            {
                "role": "assistant",
                "content": "Here are tonight's jazz events...",
                "timestamp": "2024-01-15T10:00:02Z",
                "events_returned": ["event_123", "event_456"]
            }
        ],

        # Summary
        "message_count": 4,
        "started_at": "2024-01-15T10:00:00Z",
        "ended_at": "2024-01-15T10:15:00Z",
        "topics": ["jazz", "amsterdam", "tonight"],
        "satisfaction_score": null,  # If collected

        # Context
        "conversation_type": "event_discovery",  # or "event_creation"
        "resulted_in_booking": false
    }
}
```

### Collection 5: `response_cache` (Performance Cache)

**Purpose**: Cache frequent queries and responses

```python
{
    # Document ID: cache_key (hash of query)

    # No vector needed

    # Document (cached response)
    "document": "Here are jazz events tonight in Amsterdam: ...",

    # Metadata
    "metadata": {
        # Cache Key
        "cache_key": "hash_of_normalized_query",
        "original_query": "jazz tonight amsterdam",
        "normalized_query": "jazz 2024-01-15 amsterdam",

        # Response
        "response_type": "template",  # or "hybrid", "llm"
        "events_returned": ["event_123", "event_456"],
        "response_cost_usd": 0.0,

        # Cache Management
        "created_at": "2024-01-15T10:00:00Z",
        "expires_at": "2024-01-15T22:00:00Z",  # Same day
        "hit_count": 15,
        "last_accessed": "2024-01-15T14:30:00Z",

        # Invalidation
        "invalidate_on": ["2024-01-15", "event_123_update"],
        "cache_level": "L3"
    }
}
```

### Collection 6: `organizers` (Event Organizers)

**Purpose**: Store organizer profiles and their events

```python
{
    # Document ID: organizer_id

    # No vector needed

    # Document
    "document": "",

    # Metadata
    "metadata": {
        # Profile
        "organizer_id": "org_123",
        "name": "Amsterdam Jazz Productions",
        "email": "info@example.com",
        "verified": true,

        # Events
        "events_created": ["event_123", "event_456"],
        "active_events": 2,
        "total_events": 15,

        # Performance
        "average_attendance": 250,
        "total_tickets_sold": 3750,

        # Account
        "created_at": "2023-06-15T00:00:00Z",
        "subscription_tier": "premium",
        "monthly_ingestion_count": 5,
        "monthly_enrichment_cost_usd": 2.50
    }
}
```

### Collection 7: `analytics` (System Analytics - NEW)

**Purpose**: Track system usage and performance

```python
{
    # Document ID: analytics_event_id (timestamp-based)

    # No vector needed

    # Document
    "document": "",

    # Metadata
    "metadata": {
        # Event Info
        "event_type": "search_query",  # or "ingestion", "enrichment"
        "timestamp": "2024-01-15T10:00:00Z",

        # Query Analytics
        "query": "jazz tonight",
        "query_language": "en",
        "query_complexity": "simple",
        "response_time_ms": 145,
        "cache_hit": false,

        # Results
        "results_count": 3,
        "events_returned": ["event_123"],

        # User
        "session_id": "sess_xyz789",
        "user_id": "user_abc123",  # If known

        # Cost
        "cost_usd": 0.0,
        "llm_tokens_used": 0,

        # Performance
        "database_latency_ms": 45,
        "total_latency_ms": 145
    }
}
```

### Collection 8: `enrichment_queue` (Background Jobs)

**Purpose**: Track enrichment and async jobs

```python
{
    # Document ID: job_id

    # No vector needed

    # Document
    "document": "",

    # Metadata
    "metadata": {
        # Job Info
        "job_id": "job_999",
        "job_type": "enrichment",
        "status": "pending",  # "processing", "completed", "failed"

        # Target
        "event_id": "event_123",
        "entity_name": "Paradiso",
        "entity_type": "venue",

        # Processing
        "created_at": "2024-01-15T10:00:00Z",
        "started_at": null,
        "completed_at": null,
        "retry_count": 0,

        # Results
        "enrichment_source": null,
        "data_found": null,
        "cost_usd": null,
        "error": null
    }
}
```

---

## Migration Impact on Data Flow

### Before (Current State)

```
User Query → Redis (temp session) → Pinecone + Firestore (parallel) → Fusion → Redis (temp cache) → Response
```

### After (With ChromaDB)

```
User Query → ChromaDB (sessions) → ChromaDB (events - single query) → ChromaDB (cache) → Response
                    ↓
            ChromaDB (conversations - persistent history)
                    ↓
            ChromaDB (users - persistent preferences)
```

---

## Key Benefits of ChromaDB Collections

### 1. **Unified User Context**

- Sessions, conversations, and preferences all in one place
- No more losing conversation history after 30 minutes
- User preferences persist across sessions

### 2. **Single Query Interface**

```python
# Instead of parallel Pinecone + Firestore:
results = chromadb.events.query(
    query_texts=["jazz tonight"],  # Semantic search
    where={"city": "Amsterdam", "date": "2024-01-15"},  # Filters
    n_results=10
)
```

### 3. **Atomic Operations**

- Event + enrichment data stored together
- No sync issues between vector and metadata
- Consistent state always

### 4. **Better Analytics**

- Track all queries and performance
- Understand user behavior
- Optimize based on real usage

---

## Critical Data Gaps to Address

### Currently Missing (Need to Implement)

1. **User Profiles** - No persistent user data
2. **Conversation History** - Deleted after 30 minutes
3. **Analytics** - No tracking of usage patterns
4. **Enrichment Results** - Never actually stored
5. **Feedback Loops** - No way to improve based on user behavior

### Currently Temporary (Need Persistence)

1. **Session Context** - Only in Redis
2. **Organizer Data** - Lost after 24 hours
3. **Search History** - Never saved
4. **User Preferences** - Re-detected each session

---

## Implementation Priority

### Phase 1: Core Migration (Required)

1. `events` - Main data collection
2. `response_cache` - Performance critical
3. `sessions` - Active session tracking

### Phase 2: User Experience (High Value)

4. `users` - Persistent profiles
5. `conversations` - Chat history

### Phase 3: Business Features (Growth)

6. `organizers` - Organizer management
7. `analytics` - Usage tracking
8. `enrichment_queue` - Job management

---

## Storage Estimates

| Collection       | Documents | Avg Size | Total Size | Growth Rate        |
| ---------------- | --------- | -------- | ---------- | ------------------ |
| events           | 10,000    | 5 KB     | 50 MB      | 100/day            |
| users            | 50,000    | 2 KB     | 100 MB     | 500/day            |
| sessions         | 1,000     | 1 KB     | 1 MB       | 1000/day (cycling) |
| conversations    | 100,000   | 10 KB    | 1 GB       | 5000/day           |
| response_cache   | 10,000    | 3 KB     | 30 MB      | 1000/day (cycling) |
| organizers       | 1,000     | 2 KB     | 2 MB       | 10/day             |
| analytics        | 1,000,000 | 0.5 KB   | 500 MB     | 10,000/day         |
| enrichment_queue | 100       | 1 KB     | 100 KB     | 100/day (cycling)  |

**Total Initial**: ~1.7 GB  
**Monthly Growth**: ~15 GB  
**ChromaDB Cloud Cost**: $40/month (includes 100GB storage)

---

## Conclusion

The current system **loses critical user context** because it only stores sessions temporarily in Redis. ChromaDB migration would not only simplify the dual-database complexity but also enable:

1. **Persistent user profiles and preferences**
2. **Full conversation history for context**
3. **Analytics for system improvement**
4. **Single source of truth for all data**

Instead of just storing events, ChromaDB should manage **8 collections** covering the complete data lifecycle from user profiles to analytics.

---

_Data Model Assessment Complete - December 2024_
