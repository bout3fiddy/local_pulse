## Deployment — Context-First Architecture on Railway

### Architecture Overview

Three Railway services + external vector database:

1. **Web Service** - Static files, HTMX templates, SSE proxy
2. **API Service** - FastAPI, LangGraph execution, context retrieval
3. **Background Service** - Enrichment workers for context enhancement
4. **Pinecone** - Vector database for context storage and semantic search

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

# Enrichment
TAVILY_API_KEY: ${{secrets.TAVILY_KEY}}

# Monitoring
LOG_LEVEL: INFO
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
        "redis": await check_redis()
    }

    return {
        "status": "healthy" if all(checks.values()) else "unhealthy",
        "checks": checks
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
    # Test context generation
    context = await generate_poster_context(test_image)
    assert len(context) > 100

    # Test vector search
    embedding = await generate_embeddings("test query")
    results = await search_contexts(embedding)
    assert len(results) > 0

    # Test enrichment
    job_id = await queue_enrichment("test_context_id")
    assert job_id is not None
```

### Monitoring

#### Key Metrics

- **Context Quality**: Average context length, enrichment count
- **Search Performance**: Query latency, relevance scores
- **Cache Hit Rate**: By tier (memory/Redis/Pinecone)
- **Enrichment Queue**: Depth, processing time
- **Embedding Cost**: Tokens used, API calls

#### Alerts

```yaml
- name: low_context_quality
  condition: avg_context_length < 200 words
  severity: warning

- name: poor_search_relevance
  condition: avg_similarity_score < 0.7
  severity: warning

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

### Migration from v2

```python
# scripts/migrate_to_contexts.py
async def migrate():
    # Get old structured data
    old_events = firestore.collection("events").get()

    for event in old_events:
        # Convert to natural language
        context = convert_to_context(event)

        # Generate embeddings
        embeddings = await generate_embeddings(context)

        # Store in Pinecone
        await store_context(
            id=event.id,
            content=context,
            embeddings=embeddings
        )

    print(f"Migrated {len(old_events)} events")
```

### Deployment Checklist

✅ Pinecone index created  
✅ Environment variables set  
✅ Services deployed in order  
✅ Health checks passing  
✅ Test context generation working  
✅ Search returning results  
✅ Enrichment queue processing  
✅ Monitoring configured  
✅ Backups scheduled
