## LangExtract Integration — Hybrid Context-First Architecture

### Executive Summary

De Onderbuik v3 now implements a **hybrid context-first architecture** that combines the flexibility of natural language contexts with the precision of structured metadata extraction via LangExtract.

### Key Architectural Enhancement

The system now runs **parallel processing** during ingestion:

1. **Narrative Generation** (LLM): Creates rich, natural language contexts for semantic search
2. **Metadata Extraction** (LangExtract): Extracts structured fields with source grounding for precise filtering

### Benefits of the Hybrid Approach

#### 1. Best of Both Worlds

- **Semantic Search**: "Find cozy jazz venues with intimate atmosphere"
- **Precise Filtering**: "Events in Amsterdam on March 15 under €50"
- **Hybrid Queries**: "Electronic music events" + filters for specific venue/date

#### 2. Reliability & Transparency

- **Source Grounding**: Every extracted field traces back to its source location
- **Confidence Scores**: Know how certain the extraction is
- **No Manual Parsing**: LangExtract handles structure extraction reliably

#### 3. Flexibility & Evolution

- **Schema Evolution**: New entity types just need extraction schema updates
- **Backward Compatible**: Contexts remain narrative, readable by any LLM
- **Progressive Enhancement**: Can add new extracted fields dynamically

### Implementation Changes

#### Data Flow

```
Poster Image → Parallel Processing:
├── LLM → Natural Language Context → Vector DB
└── LangExtract → Structured Metadata → Firestore
```

#### Storage Strategy

- **Vector DB (Pinecone)**: Narrative contexts + embeddings
- **Firestore**: Extracted metadata with groundings + operational data
- **Redis**: Cache for both contexts and extractions

#### Search Capabilities

```python
# Pure semantic
results = search("intimate jazz venues")

# Pure structured
results = filter(city="Amsterdam", date="2024-03-15")

# Hybrid
results = hybrid_search(
    query="electronic music",
    filters={"venue": "Paradiso", "price_max": 50}
)
```

### Data Architecture

#### Collections Structure

- ✅ `context_contents` (full narrative texts)
- ✅ `context_metadata` (LangExtract fields + groundings)
- ✅ `enrichment_jobs` (background processing)
- ✅ `cost_logs` (API usage tracking)

### Testing Requirements

#### Accuracy Targets

- Metadata extraction accuracy > 90%
- Source grounding confidence > 0.85
- Filter precision = 100% (exact matches)
- Semantic relevance > 0.75

#### Performance Targets

- Parallel extraction < 2s
- Hybrid search < 600ms
- Metadata filtering < 100ms

### Deployment Checklist

Before going live:

1. ✅ Configure LangExtract with OpenRouter API key
2. ✅ Define extraction schema for all entity types
3. ✅ Set up parallel processing in ingestion graph
4. ✅ Implement hybrid search endpoints
5. ✅ Initialize system with hybrid format
6. ✅ Verify extraction accuracy on test data
7. ✅ Set up clean database collections
8. ✅ Set up monitoring for extraction metrics

### Configuration

```yaml
# Environment Variables
LANGEXTRACT_CONFIDENCE_THRESHOLD: 0.85
ENABLE_SOURCE_GROUNDING: true
# Note: Model configuration is handled in settings.py
```

### Example Extraction

**Input**: Event poster image

**Parallel Output**:

1. **Context** (for semantic search):

```text
Electronic music showcase at Paradiso Amsterdam on March 15, 2024.
Features DJ Koze known for blending ambient and house music...
```

2. **Metadata** (for filtering):

```json
{
  "fields": {
    "city": "Amsterdam",
    "venue_name": "Paradiso",
    "event_date": "2024-03-15",
    "artist_names": ["DJ Koze"],
    "price_min": 35,
    "price_max": 45
  },
  "groundings": {
    "city": { "source": "line 1, chars 28-37", "confidence": 0.96 },
    "venue_name": { "source": "line 1, chars 18-26", "confidence": 0.98 }
  }
}
```

### Success Metrics

The hybrid approach is successful when:

- Users can search conceptually AND filter precisely
- Every piece of information is traceable to its source
- New entity types work without code changes
- Search results are both relevant and accurate
- The system maintains the flexibility of v3 with the reliability users expect
