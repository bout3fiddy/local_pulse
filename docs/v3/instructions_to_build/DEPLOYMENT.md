## Deployment — Context-First Architecture on Railway

### Architecture Overview

Three Railway services + external data stores:

1. **Web Service** - Static files, HTMX templates, SSE proxy
2. **API Service** - FastAPI, LangGraph execution, hybrid search
3. **Background Service** - Enrichment workers for context enhancement
4. **Pinecone** - Vector database for context storage and semantic search
5. **Firestore** - Structured metadata from LangExtract + operational data
6. **Redis** - Caching layer for contexts and extractions

### Service Configurations

#### Web Service

```yaml
build:
  dockerfile: Dockerfile.web
deploy:
  startCommand: nginx -g 'daemon off;'
  healthcheckPath: /health
  numReplicas: 2
```

Nginx configuration:

```nginx
server {
    listen $PORT;

    location /static {
        root /app/web;
        expires 1d;
    }

    location /api/sse {
        proxy_pass http://api-service.railway.internal:8000;
        proxy_buffering off;
        proxy_cache off;
    }

    location /api {
        proxy_pass http://api-service.railway.internal:8000;
    }
}
```

#### API Service

```yaml
build:
  dockerfile: Dockerfile.api
deploy:
  startCommand: uvicorn api.main:app --host 0.0.0.0 --port $PORT
  healthcheckPath: /health
  numReplicas: 3
```

Startup:

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize connections
    app.state.pinecone = pinecone.Index("contexts")
    app.state.firestore = firestore.Client()
    app.state.redis = await aioredis.create_redis_pool()

    yield

    # Cleanup
    app.state.redis.close()
```

#### Background Service

```yaml
build:
  dockerfile: Dockerfile.worker
deploy:
  startCommand: python -m jobs.worker
  numReplicas: 2
```

### External Services

#### Pinecone (Vector Database)

```yaml
PINECONE_API_KEY: ${{secrets.PINECONE_KEY}}
PINECONE_INDEX: contexts
PINECONE_DIMENSION: 768
PINECONE_METRIC: cosine
```

#### Redis (Context Cache)

```yaml
REDIS_URL: ${{Redis.REDIS_URL}}
REDIS_MAX_CONNECTIONS: 50
```

#### Firestore (Metadata & Full Content)

```yaml
GOOGLE_CLOUD_PROJECT: ${{secrets.GCP_PROJECT}}
GOOGLE_APPLICATION_CREDENTIALS: /app/credentials.json
```

### Environment Variables

#### Shared

```yaml
# LLM & Embeddings
OPENROUTER_API_KEY: ${{secrets.OPENROUTER_KEY}}

# LangExtract for metadata
LANGEXTRACT_CONFIDENCE_THRESHOLD: 0.85
# Note: Model configuration is handled in settings.py

# Enrichment
TAVILY_API_KEY: ${{secrets.TAVILY_KEY}}

# Monitoring
LOG_LEVEL: INFO
ENABLE_SOURCE_GROUNDING: true
```

#### API Service

```yaml
# Rate Limiting
RATE_LIMIT_PER_MINUTE: 30

# Context Assembly
MAX_CONTEXT_TOKENS: 3200 # 40% of 8k window
```

#### Background Service

```yaml
# Worker Config
ENRICHMENT_TIMEOUT: 300
MAX_ENRICHMENT_RETRIES: 3
```

### Health Checks

#### API Service

```python
@app.get("/health")
async def health():
    checks = {
        "pinecone": await check_pinecone(),
        "firestore": check_firestore(),
        "redis": await check_redis(),
        "langextract": await check_langextract()
    }

    return {
        "status": "healthy" if all(checks.values()) else "unhealthy",
        "checks": checks,
        "metadata_accuracy": await get_extraction_metrics()
    }

async def check_pinecone():
    try:
        stats = app.state.pinecone.describe_index_stats()
        return stats.total_vector_count > 0
    except:
        return False
```

### Deployment Process

#### 1. Initialize Vector Database

```python
# scripts/init_pinecone.py
import pinecone

pinecone.init(api_key=os.getenv("PINECONE_API_KEY"))

if "contexts" not in pinecone.list_indexes():
    pinecone.create_index(
        name="contexts",
        dimension=768,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-west-2")
    )
```

#### 2. Deploy Services

```bash
# Deploy in order
railway up background-service
railway up api-service
railway up web-service
```

#### 3. Verify Deployment

```python
# scripts/verify_deployment.py
async def verify():
    # Test hybrid extraction
    context, metadata = await hybrid_extract(test_image)
    assert len(context) > 100
    assert "city" in metadata["fields"]
    assert metadata["confidence"]["overall"] > 0.85

    # Test pure semantic search
    embedding = await generate_embeddings("jazz events")
    semantic_results = await search_contexts(embedding)
    assert len(semantic_results) > 0

    # Test metadata filtering
    filter_results = await search_with_filters(
        city="Amsterdam",
        date="2024-03-15"
    )
    assert all(r.metadata["city"] == "Amsterdam" for r in filter_results)

    # Test hybrid search
    hybrid_results = await hybrid_search(
        query="electronic music",
        filters={"venue_name": "Paradiso"}
    )
    assert len(hybrid_results) > 0

    # Test enrichment
    job_id = await queue_enrichment("test_context_id")
    assert job_id is not None

    # Verify no legacy collections
    collections = firestore.collections()
    legacy = ["events", "venues", "artists", "entity", "raw_data"]
    assert not any(c.id in legacy for c in collections)
```

### Monitoring

#### Key Metrics

- **Context Quality**: Average context length, enrichment count
- **Extraction Accuracy**: LangExtract precision, confidence scores
- **Source Grounding**: Percentage of fields with high-confidence sources
- **Search Performance**:
  - Semantic search latency
  - Metadata filter performance
  - Hybrid search effectiveness
- **Cache Hit Rate**: By tier (memory/Redis/Pinecone)
- **Filter Precision**: Exact match rate for city/date/venue filters
- **Enrichment Queue**: Depth, processing time
- **API Costs**:
  - Embedding tokens
  - LLM context generation
  - LangExtract extraction calls

#### Alerts

```yaml
- name: low_context_quality
  condition: avg_context_length < 200 words
  severity: warning

- name: poor_extraction_accuracy
  condition: langextract_confidence < 0.85
  severity: warning

- name: missing_groundings
  condition: fields_without_grounding > 10%
  severity: warning

- name: poor_search_relevance
  condition: avg_similarity_score < 0.7
  severity: warning

- name: filter_failures
  condition: metadata_filter_errors > 0
  severity: critical

- name: enrichment_backlog
  condition: queue_depth > 100
  severity: critical
```

### Scaling Strategy

#### API Service

- Scale on CPU > 60% or latency p95 > 1s
- Min: 2, Max: 10 replicas

#### Background Service

- Scale on queue depth > 50
- Min: 1, Max: 5 replicas

#### Vector Database

- Pinecone auto-scales
- Monitor query latency
- Add read replicas if needed

### Cost Optimization

#### Embedding Caching

- Cache embeddings for 7 days
- Reuse for identical text
- Saves ~80% on embedding costs

#### Context Compression

- Summarize old contexts
- Keep recent contexts full
- Reduce storage costs

#### Smart Enrichment

- Skip enrichment for high-similarity duplicates
- Batch Tavily searches
- Cache enrichment results

### Disaster Recovery

#### Backup Strategy

- Pinecone: Daily backups via API
- Firestore: Automated daily backups
- Redis: Not critical (cache only)

#### Recovery Plan

1. Restore Pinecone index from backup
2. Restore Firestore metadata
3. Rebuild Redis cache from vectors
4. Resume processing

### Data Initialization

For setting up the initial data structure:

```python
# scripts/initialize_data.py
async def initialize_system():
    """Initialize the system with sample data for testing."""

    # Sample event data for testing
    sample_events = [
        {
            "name": "Techno Night",
            "venue": "Paradiso",
            "city": "Amsterdam",
            "date": "2024-03-15T22:00:00",
            "artists": ["DJ Koze", "Motor City Drum Ensemble"],
            "description": "Electronic music showcase featuring Berlin-based artists"
        },
        {
            "name": "Jazz Evening",
            "venue": "Bimhuis",
            "city": "Amsterdam",
            "date": "2024-03-16T20:30:00",
            "artists": ["Amsterdam Jazz Trio"],
            "description": "Intimate jazz performance with local musicians"
        }
    ]

    for event_data in sample_events:
        # Generate natural language context
        context = await generate_narrative_context(event_data)

        # Extract structured metadata using LangExtract
        metadata = await lang_extract.extract(
            context,
            schema=event_schema,
            include_groundings=True
        )

        # Generate embeddings for context
        embeddings = await generate_embeddings(context)

        # Store hybrid data
        doc_id = generate_id()

        # Store context in Pinecone
        await pinecone.store(
            id=doc_id,
            content=context,
            embeddings=embeddings
        )

        # Store metadata in Firestore
        await firestore.collection("context_metadata").document(doc_id).set({
            **metadata["fields"],
            "extraction_groundings": metadata["groundings"],
            "extraction_confidence": metadata["confidence"],
            "source_type": "initialization",
            "created_at": firestore.SERVER_TIMESTAMP
        })

    print(f"Initialized {len(sample_events)} sample events")
```

### Deployment Checklist

✅ Pinecone index created  
✅ Firestore collections initialized  
✅ LangExtract configured with schema  
✅ Environment variables set (including LANGEXTRACT\_\*)  
✅ Services deployed in order  
✅ Health checks passing  
✅ Hybrid extraction working (context + metadata)  
✅ Semantic search returning results  
✅ Metadata filters working precisely  
✅ Source groundings being captured  
✅ Enrichment queue processing  
✅ Sample data initialized  
✅ System fully operational  
✅ Monitoring configured  
✅ Backups scheduled
