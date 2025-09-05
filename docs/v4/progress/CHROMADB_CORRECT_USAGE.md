# ChromaDB Correct Usage Guide

## Key Discovery: ChromaDB Has Built-in Embeddings!

ChromaDB provides its own embedding functions and doesn't require external embedding services like OpenAI for basic functionality. This can significantly reduce costs and complexity.

## Embedding Options in ChromaDB

### Option 1: Use ChromaDB's Default Embedding (FREE - No API Keys!)

```python
import chromadb

# ChromaDB will use its default embedding function (all-MiniLM-L6-v2)
client = chromadb.Client()
collection = client.get_or_create_collection(name="events")

# ChromaDB automatically generates embeddings!
collection.add(
    documents=["Jazz night at Paradiso"],  # ChromaDB will embed this
    metadatas=[{"venue": "Paradiso", "date": "2024-03-22"}],
    ids=["event_001"]
)

# Query - ChromaDB handles embedding the query too!
results = collection.query(
    query_texts=["jazz concerts tonight"],
    n_results=10
)
```

### Option 2: Use OpenAI Embeddings (Optional, for better quality)

```python
import chromadb
from chromadb.utils import embedding_functions

# Only use OpenAI if you need higher quality embeddings
openai_ef = embedding_functions.OpenAIEmbeddingFunction(
    api_key="your-openai-key",
    model_name="text-embedding-3-small"
)

collection = client.get_or_create_collection(
    name="events",
    embedding_function=openai_ef  # Optional: Use OpenAI
)
```

### Option 3: Use Sentence Transformers (FREE, Better than default)

```python
from chromadb.utils import embedding_functions

# Better quality than default, still free!
sentence_transformer_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="all-mpnet-base-v2"  # Or any HuggingFace model
)

collection = client.get_or_create_collection(
    name="events",
    embedding_function=sentence_transformer_ef
)
```

## Correct Worker Implementation

```python
# docs/v4/recipes/003_worker_pool.md - CORRECTED VERSION

import chromadb
from chromadb.utils import embedding_functions

class ExtractionWorker(BaseWorker):
    def __init__(self, context: WorkerContext):
        super().__init__(context, JobType.EXTRACTION, max_concurrent=2)
        self.extractor = UnifiedExtractor()

        # Option A: Use FREE default embeddings
        self.events_collection = context.chromadb.get_or_create_collection(
            name="events"
            # No embedding_function needed - uses default!
        )

        # Option B: Use OpenAI only if needed for quality
        # config = SystemConfig()
        # openai_ef = embedding_functions.OpenAIEmbeddingFunction(
        #     api_key=config.models.openai_api_key,
        #     model_name="text-embedding-3-small"
        # )
        # self.events_collection = context.chromadb.get_or_create_collection(
        #     name="events",
        #     embedding_function=openai_ef
        # )

    async def process(self, job: ExtractionJob) -> Dict[str, Any]:
        # Extract event
        extracted = await self.extractor.extract(...)

        # ChromaDB handles embeddings automatically!
        self.events_collection.add(
            ids=[event_id],
            documents=[extracted.narrative or ""],  # ChromaDB will embed this
            metadatas={
                "event_name": extracted.event_name,
                "venue": extracted.venue_name,
                "date": extracted.date,
                # ... other metadata
            }
        )
        # No manual embedding generation needed!
```

## Querying ChromaDB Correctly

```python
# Semantic search - ChromaDB handles query embedding
results = collection.query(
    query_texts=["jazz concerts this weekend"],
    n_results=10,
    where={"date": {"$gte": "2024-03-20"}},  # Metadata filtering
    include=["metadatas", "documents", "distances"]
)

# Get by ID - no embedding needed
event = collection.get(
    ids=["evt_123"],
    include=["metadatas", "documents"]
)

# Filter by metadata only - no embedding computation
friday_events = collection.get(
    where={"day_of_week": "Friday"},
    include=["metadatas", "documents"]
)
```

## Cost Comparison

| Approach                  | Embedding Model        | Cost            | Quality | Setup            |
| ------------------------- | ---------------------- | --------------- | ------- | ---------------- |
| **ChromaDB Default**      | all-MiniLM-L6-v2       | **FREE**        | Good    | Zero config      |
| **Sentence Transformers** | Various HF models      | **FREE**        | Better  | Local model      |
| **OpenAI**                | text-embedding-3-small | $0.02/1M tokens | Best    | Requires API key |

## Recommendations

1. **Start with ChromaDB's default embeddings** - They're free and good enough for most use cases
2. **Only use OpenAI embeddings if you need:**
   - Maximum semantic search quality
   - Consistency with other OpenAI models
   - Specific domain expertise
3. **Consider Sentence Transformers for:**
   - Better quality than default
   - Still free (runs locally)
   - More model options

## Migration Path

### Phase 1: Remove unnecessary embedding service

- Remove `OpenAIEmbeddingService` usage from workers
- Let ChromaDB handle embeddings with its default

### Phase 2: Test and evaluate

- Test search quality with default embeddings
- Measure performance and costs

### Phase 3: Optimize if needed

- If search quality is insufficient, add OpenAI embeddings
- If costs are a concern, try Sentence Transformers

## Multimodal Support

According to [ChromaDB's multimodal docs](https://docs.trychroma.com/docs/embeddings/multimodal), ChromaDB also supports multimodal embeddings for images, which could be useful for poster analysis:

```python
from chromadb.utils.embedding_functions import OpenCLIPEmbeddingFunction

# For poster images
multimodal_ef = OpenCLIPEmbeddingFunction()

posters_collection = client.get_or_create_collection(
    name="event_posters",
    embedding_function=multimodal_ef
)

# Add poster with image
posters_collection.add(
    images=[poster_image],  # Can embed images directly!
    metadatas=[{"event_id": "evt_123"}],
    ids=["poster_001"]
)
```

## Conclusion

The current v4 implementation is over-engineered. ChromaDB's built-in embedding capabilities eliminate the need for:

1. Separate OpenAI API calls for embeddings
2. Manual embedding generation
3. Complex embedding service classes
4. Additional API key management (for embeddings)

This could save significant costs and reduce complexity!
