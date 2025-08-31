# Query System Guide - De Onderbuik v2

## 🎯 Overview

The De Onderbuik v2 query system allows natural language queries to search for events. The system uses intelligent intent detection to route queries to the appropriate search backend.

## 📊 Current Status

### ✅ Working

- **Text-based search**: Direct event name searches work perfectly
- **API endpoints**: Query processing endpoints are functional
- **Intent detection**: System correctly identifies query types
- **Cost tracking**: All operations are tracked with accurate costs

### ⚠️ Limitations

- **Firestore indexes needed**: Compound queries require manual index creation
- **Manual enrichment**: New events need manual processing from raw_events to enriched_events
- **Limited test data**: Only 2 events currently in the database

## 🔍 Query Types

### 1. Text Search (Working)

Search by event name, artist, or venue name:

```bash
# Examples that work:
"LOOSE ENDS"
"THE BUG CLUB"
"BETON-T"
```

### 2. Structured Queries (Requires Indexes)

Location, date, and price-based queries:

```bash
# These need Firestore indexes:
"events in utrecht"
"events this weekend"
"events under €30"
```

### 3. Semantic Queries (Limited)

Similarity and vibe-based searches:

```bash
"electronic music events"
"events with good vibes"
```

### 4. Entity Lookups (Working)

Specific metadata queries:

```bash
"what's the venue for LOOSE ENDS"
"when is LOOSE ENDS happening"
```

## 🚀 Quick Start

### 1. Start the API Server

```bash
cd de_onderbuik_v2
poetry run uvicorn api.main:app --port 8001
```

### 2. Test with curl

```bash
# Text search (works immediately)
curl -X POST http://localhost:8001/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "LOOSE ENDS", "limit": 5}' | python -m json.tool

# Structured query (needs index)
curl -X POST http://localhost:8001/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "events in utrecht", "limit": 5}' | python -m json.tool
```

## 🗃️ Database Structure

### raw_events Collection

Stores extracted event data from image processing:

```json
{
  "perceptual_hash": "8e5fba28a5e5c9c0",
  "event_data": {
    "extracted_data": {
      "event_name": "LOOSE ENDS",
      "date": "Saturday 23 August",
      "venue": "BETON-T",
      "location": "UTRECHT",
      "artists": ["THE BUG CLUB", ...],
      "price": "NO TICKETS"
    }
  }
}
```

### enriched_events Collection

Structured data optimized for queries:

```json
{
  "event_name": "LOOSE ENDS",
  "event_date": "2026-08-23T00:00:00Z",
  "venue_name": "BETON-T",
  "venue_city": "Utrecht",
  "artists": ["THE BUG CLUB", ...],
  "price_amount": null,
  "search_text": "loose ends the bug club ...",
  "event_category": "music"
}
```

## 🔧 Populating Events

### From Raw Events

Run the enrichment script to process raw events:

```bash
cd de_onderbuik_v2
poetry run python scripts/populate_enriched_events.py
```

### Processing New Images

```bash
# Process an image to create a raw event
curl -X POST http://localhost:8001/api/process \
  -F "file=@/path/to/event_poster.jpg"

# Then run enrichment script
poetry run python scripts/populate_enriched_events.py
```

## 🐛 Troubleshooting

### "Query requires an index" Error

This occurs for compound queries. Solutions:

1. Click the Firebase Console link in the error message
2. Create the suggested composite index
3. Wait 2-3 minutes for index to build
4. Retry the query

### No Results Returned

Check if events exist:

```python
import asyncio
from google.cloud import firestore

async def check():
    db = firestore.AsyncClient()
    docs = await db.collection('enriched_events').limit(5).get()
    print(f"Found {len(docs)} enriched events")

asyncio.run(check())
```

### Cost Tracker Errors

If you see 'service_summary' KeyError:

- The fix has been applied to cost_tracker.py
- Restart the API server to load the fix

## 📈 Performance Metrics

- **Text search**: ~850ms average response time
- **Query parsing**: < 50ms
- **Database read**: 1 document = $0.0000006
- **Typical query cost**: < $0.000001

## 🔮 Future Improvements

1. **Automatic Enrichment Pipeline**

   - Trigger enrichment when raw events are stored
   - Implement event-driven workflow

2. **Better Query Understanding**

   - Improved date parsing ("this weekend", "tomorrow")
   - Location aliases ("A'dam" → "Amsterdam")
   - Multi-language support (Dutch/English)

3. **Index Management**

   - Automated index creation scripts
   - Query plan optimization

4. **Caching Layer**
   - Redis for frequent queries
   - Embedding cache for semantic search

## 📝 Example API Response

```json
{
  "success": true,
  "data": {
    "query": "LOOSE ENDS",
    "intent": {
      "type": "semantic",
      "confidence": 0.6,
      "semantic_query": "LOOSE ENDS"
    },
    "results": [
      {
        "event_name": "LOOSE ENDS",
        "event_date": "2026-08-23T00:00:00Z",
        "venue_name": "BETON-T",
        "venue_city": "Utrecht",
        "artists": ["THE BUG CLUB", "BOWL", ...],
        "website": "LOOSEENDSFESTIVAL.NL"
      }
    ],
    "total_cost_usd": 0.0000006
  },
  "request_id": "1fa0f711-493d-4adb-a8d3-2f81306565f2",
  "processing_time_ms": 869.717
}
```

## 🔗 Related Documentation

- [IMPLEMENTATION_PLAN.md](./IMPLEMENTATION_PLAN.md) - Technical fixes and issues
- [CRITICAL_ISSUES_SUMMARY.md](./CRITICAL_ISSUES_SUMMARY.md) - Known problems
- [API Documentation](../api/README.md) - Full API reference
