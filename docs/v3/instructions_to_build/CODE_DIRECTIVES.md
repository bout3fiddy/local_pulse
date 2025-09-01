## De Onderbuik v3 — Code Directives & Implementation Guidance

### Folder Architecture

A clean separation of concerns enabling different engineers to work independently:

```
de_onderbuik_v3/
│
├── core/                      # Core business logic (Architect domain)
│   ├── __init__.py
│   ├── models/               # Pydantic models
│   │   ├── context.py       # ContextDocument model
│   │   ├── state.py         # Graph state models
│   │   └── metadata.py      # Metadata models
│   ├── interfaces/          # Abstract interfaces
│   │   ├── storage.py       # Storage interface
│   │   ├── search.py        # Search interface
│   │   └── llm.py          # LLM interface
│   └── config/
│       ├── settings.py      # Configuration management
│       └── constants.py     # System constants
│
├── ai/                       # AI/LLM components (AI Engineer domain)
│   ├── __init__.py
│   ├── graphs/              # LangGraph definitions
│   │   ├── ingestion.py    # Poster → Context graph
│   │   ├── conversation.py # Query → Response graph
│   │   ├── enrichment.py   # Background enhancement
│   │   └── registry.py     # Graph registration
│   ├── tools/               # LangChain tools
│   │   ├── context_generator.py
│   │   ├── metadata_extractor.py  # LangExtract integration
│   │   ├── embeddings.py
│   │   ├── search.py
│   │   └── enrichment.py
│   ├── prompts/             # Prompt templates
│   │   ├── extraction.py
│   │   ├── synthesis.py
│   │   └── conversation.py
│   └── chains/              # LangChain components
│       ├── context_chain.py
│       └── query_chain.py
│
├── storage/                  # Storage layer (Database Manager domain)
│   ├── __init__.py
│   ├── vector/              # Vector database adapters
│   │   ├── pinecone_adapter.py
│   │   ├── weaviate_adapter.py
│   │   └── mock_adapter.py # For testing
│   ├── document/            # Document storage
│   │   ├── firestore_adapter.py
│   │   └── local_adapter.py
│   ├── cache/               # Caching layer
│   │   ├── redis_adapter.py
│   │   ├── memory_cache.py
│   │   └── manager.py
│   └── initialization/     # Data initialization
│       └── sample_data.py
│
├── api/                      # API layer (Platform Engineer domain)
│   ├── __init__.py
│   ├── main.py              # FastAPI app
│   ├── routes/
│   │   ├── ingestion.py    # Upload endpoints
│   │   ├── chat.py         # Conversation endpoints
│   │   ├── context.py      # Context CRUD
│   │   └── health.py       # Health checks
│   ├── middleware/
│   │   ├── auth.py         # Authentication
│   │   ├── cors.py         # CORS handling
│   │   ├── rate_limit.py   # Rate limiting
│   │   └── cost_tracking.py
│   └── dependencies/        # FastAPI dependencies
│       └── injection.py
│
├── interfaces/               # User interfaces (Frontend Engineer domain)
│   ├── cli/                 # CLI interface
│   │   ├── __init__.py
│   │   ├── app.py          # Main CLI app
│   │   ├── commands/       # CLI commands
│   │   │   ├── upload.py
│   │   │   ├── chat.py
│   │   │   └── search.py
│   │   └── formatters/     # Output formatting
│   │       └── rich_output.py
│   ├── web/                 # Web interface
│   │   ├── templates/      # HTMX templates
│   │   │   ├── base.html
│   │   │   ├── chat.html
│   │   │   └── upload.html
│   │   └── static/         # CSS/JS
│   │       ├── style.css
│   │       └── htmx.min.js
│   └── sdk/                 # Python SDK
│       ├── client.py
│       └── models.py
│
├── infra/                    # Infrastructure (Platform Engineer domain)
│   ├── docker/
│   │   ├── Dockerfile.api
│   │   ├── Dockerfile.worker
│   │   └── docker-compose.yml
│   ├── railway/
│   │   ├── railway.toml
│   │   └── deploy.sh
│   ├── kubernetes/          # Future K8s configs
│   │   └── manifests/
│   └── terraform/           # IaC if needed
│       └── main.tf
│
├── workers/                  # Background workers (Platform Engineer domain)
│   ├── __init__.py
│   ├── enrichment_worker.py
│   ├── queue_manager.py
│   └── job_processor.py
│
├── monitoring/               # Observability (Platform Engineer domain)
│   ├── __init__.py
│   ├── metrics.py          # Prometheus metrics
│   ├── tracing.py          # OpenTelemetry
│   ├── logging_config.py   # Structured logging
│   └── health.py           # Health checks
│
├── tests/                    # Test suite
│   ├── unit/               # Unit tests per module
│   │   ├── test_context_model.py
│   │   ├── test_embeddings.py
│   │   └── test_search.py
│   ├── integration/        # Integration tests
│   │   ├── test_ingestion_flow.py
│   │   ├── test_enrichment.py
│   │   └── test_conversation.py
│   ├── e2e/                # End-to-end tests
│   │   └── test_full_flow.py
│   ├── fixtures/           # Test fixtures
│   │   ├── contexts.py
│   │   └── images.py
│   └── mocks/              # Mock implementations
│       ├── mock_llm.py
│       └── mock_vector_store.py
│
├── scripts/                  # Utility scripts (DevOps domain)
│   ├── init_pinecone.py
│   ├── initialize_data.py
│   ├── validate_deployment.py
│   └── benchmark.py
│
├── notebooks/               # Jupyter notebooks for experiments
│   ├── prompt_testing.ipynb
│   ├── embedding_analysis.ipynb
│   └── context_quality.ipynb
│
├── langchain/               # LangChain/LangSmith configs
│   ├── configs/
│   │   ├── development.yaml
│   │   ├── staging.yaml
│   │   └── production.yaml
│   └── experiments/        # A/B testing configs
│       └── prompt_variants.yaml
│
├── .env.example             # Environment variables template
├── pyproject.toml          # Poetry dependencies
├── Makefile                # Common commands
└── README.md               # Documentation
```

### Separation of Concerns

#### 1. Core (Architect Domain)

The architect owns the core business logic and interfaces. Changes here affect the entire system but are isolated through interfaces.

```python
# core/interfaces/storage.py
from abc import ABC, abstractmethod
from typing import List, Optional
from core.models.context import ContextDocument

class StorageInterface(ABC):
    """Abstract storage interface - implementations can vary."""

    @abstractmethod
    async def store(self, doc: ContextDocument) -> str:
        pass

    @abstractmethod
    async def search(self, embedding: List[float], top_k: int) -> List[ContextDocument]:
        pass

# This interface allows swapping Pinecone for Weaviate without touching AI code
```

#### 2. AI Components (AI Engineer Domain)

AI engineers work exclusively in the `ai/` folder, using interfaces defined in core.

```python
# ai/graphs/ingestion.py
from langgraph.graph import StateGraph
from core.models.state import IngestionState
from core.interfaces.storage import StorageInterface
from ai.tools.metadata_extractor import LangExtractTool

class IngestionGraph:
    def __init__(self, storage: StorageInterface, metadata_store: StorageInterface):
        """Dependency injection - storage implementations are provided."""
        self.storage = storage
        self.metadata_store = metadata_store
        self.extractor = LangExtractTool()
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(IngestionState)

        # Parallel processing nodes
        workflow.add_node("parallel_extraction", self.parallel_extraction_node)
        workflow.add_node("store_hybrid", self.store_hybrid_node)
        workflow.add_node("check_similarity", self.check_similarity_node)

        # Flow: extract -> check similarity -> store
        workflow.add_edge("parallel_extraction", "check_similarity")
        workflow.add_edge("check_similarity", "store_hybrid")

        return workflow.compile()

    async def parallel_extraction_node(self, state: IngestionState):
        """Run narrative generation and metadata extraction in parallel."""
        import asyncio

        # Run both extractions concurrently
        context_task = self.generate_narrative_context(state.image)
        metadata_task = self.extractor.extract_metadata(state.image)

        state.context, state.metadata = await asyncio.gather(
            context_task, metadata_task
        )
        return state

    async def generate_narrative_context(self, image):
        # Generate rich narrative context
        pass

    async def check_similarity_node(self, state: IngestionState):
        # Check for similar contexts using embeddings
        pass

    async def store_hybrid_node(self, state: IngestionState):
        # Store context in vector DB and metadata in Firestore
        await self.storage.store(state.context_document)
        await self.metadata_store.store(state.metadata)
        return state
```

#### 3. Storage Layer (Database Manager Domain)

Database managers work in `storage/` implementing interfaces without affecting AI logic.

```python
# storage/vector/pinecone_adapter.py
import pinecone
from core.interfaces.storage import StorageInterface
from core.models.context import ContextDocument

class PineconeAdapter(StorageInterface):
    """Pinecone implementation of storage interface."""

    def __init__(self, index_name: str):
        self.index = pinecone.Index(index_name)

    async def store(self, doc: ContextDocument) -> str:
        # Pinecone-specific implementation
        self.index.upsert([(
            doc.id,
            doc.embeddings,
            {"content": doc.content[:10000]}
        )])
        return doc.id

    async def search(self, embedding: List[float], top_k: int) -> List[ContextDocument]:
        # Pinecone-specific search
        results = self.index.query(vector=embedding, top_k=top_k)
        return self._convert_results(results)
```

#### 4. API Layer (Platform Engineer Domain)

Platform engineers manage API routes, middleware, and infrastructure without touching business logic.

```python
# api/main.py
from fastapi import FastAPI
from api.dependencies.injection import get_storage, get_ingestion_graph

app = FastAPI()

@app.post("/upload")
async def upload_poster(
    file: UploadFile,
    storage = Depends(get_storage),
    graph = Depends(get_ingestion_graph)
):
    """Platform engineer manages endpoint, not logic."""
    result = await graph.process(file.read())
    return {"status": "success", "context": result.context}

# api/dependencies/injection.py
def get_storage() -> StorageInterface:
    """Dependency injection - can swap implementations."""
    if os.getenv("STORAGE_BACKEND") == "pinecone":
        return PineconeAdapter()
    elif os.getenv("STORAGE_BACKEND") == "weaviate":
        return WeaviateAdapter()
    else:
        return MockAdapter()  # For testing
```

#### 5. Interfaces (Frontend Engineer Domain)

Frontend engineers work on CLI/Web without touching core logic.

```python
# interfaces/cli/commands/chat.py
import click
from rich.console import Console
from sdk.client import DeOnderbuikClient

console = Console()

@click.command()
@click.option('--query', prompt='Your question')
@click.option('--filter-city', help='Filter by city')
@click.option('--filter-date', help='Filter by date')
def chat(query: str, filter_city: str = None, filter_date: str = None):
    """CLI command - uses SDK with optional filters."""
    client = DeOnderbuikClient()

    # Build filters from extracted metadata
    filters = {}
    if filter_city:
        filters['city'] = filter_city
    if filter_date:
        filters['date'] = filter_date

    with console.status("Thinking..."):
        response = client.chat(query, filters=filters)

    console.print(response, style="green")
```

### Testing Strategy

Each domain has isolated tests:

```python
# tests/unit/test_context_model.py
def test_context_document():
    """Core model tests."""
    doc = ContextDocument(
        content="Test context",
        embeddings=[0.1] * 768
    )
    assert len(doc.embeddings) == 768

# tests/integration/test_ingestion_flow.py
@pytest.mark.asyncio
async def test_ingestion_with_mock_storage():
    """AI logic tests with mocked storage."""
    mock_storage = MockAdapter()
    graph = IngestionGraph(storage=mock_storage)

    result = await graph.process(test_image)
    assert result.context is not None
    assert mock_storage.store_called

# tests/e2e/test_full_flow.py
@pytest.mark.e2e
async def test_complete_flow():
    """Full system test with real services."""
    async with TestClient(app) as client:
        response = await client.post("/upload", files={"file": test_image})
        assert response.status_code == 200
```

### LangChain Platform Integration

Configuration for LangSmith/LangChain platform:

```yaml
# langchain/configs/development.yaml
project_name: de-onderbuik-dev
tracing: enabled
api_key: ${LANGCHAIN_API_KEY}

graphs:
  ingestion:
    # Model configuration handled in ai/config/models.py
    temperature: 0.3
    max_retries: 3

  conversation:
    # Model configuration handled in ai/config/models.py
    temperature: 0.7
    memory_window: 10

prompts:
  context_generation:
    template_id: "context-gen-v1"
    variables:
      - style: "descriptive"
      - length: "detailed"
```

### Dependency Injection

Use dependency injection throughout for flexibility:

```python
# core/config/container.py
from dependency_injector import containers, providers

class Container(containers.DeclarativeContainer):
    """DI container - swap implementations easily."""

    config = providers.Configuration()

    # Storage providers
    vector_store = providers.Singleton(
        PineconeAdapter,
        index_name=config.pinecone.index_name
    )

    cache = providers.Singleton(
        RedisCache,
        url=config.redis.url
    )

    # AI components
    ingestion_graph = providers.Factory(
        IngestionGraph,
        storage=vector_store,
        cache=cache
    )

    # Can override for testing
    @classmethod
    def override_for_testing(cls):
        cls.vector_store.override(MockVectorStore())
        cls.cache.override(MemoryCache())
```

### Environment-Based Configuration

Different configs for different environments:

```python
# core/config/settings.py
from pydantic import BaseSettings

class Settings(BaseSettings):
    # Environment
    environment: str = "development"

    # Storage backends
    vector_backend: str = "pinecone"  # or "weaviate", "mock"
    cache_backend: str = "redis"      # or "memory"

    # Feature flags
    enable_enrichment: bool = True
    enable_caching: bool = True

    # Model configs - see ai/config/models.py for actual model selection

    class Config:
        env_file = ".env"

# Can override via environment variables
# VECTOR_BACKEND=weaviate python main.py
```

### Fast Iteration Enablers

#### 1. Hot Reloading

```python
# api/main.py
if settings.environment == "development":
    import watchgod
    from watchgod import watch

    # Auto-reload on code changes
    app = FastAPI(reload=True)
```

#### 2. Mock Modes

```python
# storage/vector/mock_adapter.py
class MockAdapter(StorageInterface):
    """In-memory storage for rapid testing."""

    def __init__(self):
        self.contexts = {}
        self.response_delay = 0  # Can simulate latency

    async def store(self, doc: ContextDocument) -> str:
        await asyncio.sleep(self.response_delay)
        self.contexts[doc.id] = doc
        return doc.id
```

#### 3. CLI for Quick Testing

```makefile
# Makefile
.PHONY: test-context
test-context:  ## Test context generation
	@python -m ai.tools.context_generator --image tests/fixtures/test.jpg

.PHONY: test-search
test-search:  ## Test semantic search
	@python -m storage.vector.pinecone_adapter --query "jazz events"

.PHONY: run-local
run-local:  ## Run with local storage
	@STORAGE_BACKEND=mock CACHE_BACKEND=memory uvicorn api.main:app --reload
```

#### 4. Jupyter Notebooks for Experiments

```python
# notebooks/prompt_testing.ipynb
# Test different prompts without deploying

from ai.tools.context_generator import generate_context

prompts = [
    "Describe this event poster...",
    "Extract information from this poster...",
    "Tell me about this event..."
]

for prompt in prompts:
    context = generate_context(test_image, prompt)
    print(f"Prompt: {prompt[:50]}...")
    print(f"Context: {context[:200]}...")
    print(f"Quality: {assess_quality(context)}")
```

### Benefits of This Hybrid Architecture

1. **Best of Both Worlds**: Semantic search flexibility + metadata precision
2. **Independent Development**: Each engineer works in their domain
3. **Reliable Filtering**: LangExtract ensures accurate metadata extraction
4. **Source Grounding**: Know exactly where information was found
5. **Easy Testing**: Mock implementations for every interface
6. **Fast Swapping**: Change storage/LLM providers via config
7. **Clear Boundaries**: Interfaces define contracts between domains
8. **Rapid Iteration**: Hot reload, mocks, and notebooks for quick testing
9. **Platform Integration**: Ready for LangChain/LangSmith monitoring
10. **Scalable**: Can split into microservices later if needed

### Example: LangExtract Integration

The metadata extraction tool provides structured data with source grounding:

```python
# ai/tools/metadata_extractor.py
from langextract import LangExtract
from typing import Dict, Any

class LangExtractTool:
    """Extract structured metadata from posters using LangExtract."""

    def __init__(self):
        self.extractor = LangExtract(
            api_key=os.getenv("OPENROUTER_API_KEY"),
            # Model selection handled in ai/config/models.py
        )
        self.schema = self._define_schema()

    def _define_schema(self) -> Dict:
        """Define extraction schema for event metadata."""
        return {
            "event_date": "datetime",
            "city": "string",
            "venue_name": "string",
            "artist_names": "array[string]",
            "price_min": "float",
            "price_max": "float",
            "event_type": "string",
            "start_time": "time",
            "end_time": "time"
        }

    async def extract_metadata(self, image_content: bytes) -> Dict[str, Any]:
        """Extract structured metadata with source grounding."""

        result = await self.extractor.extract(
            content=image_content,
            schema=self.schema,
            prompt="""Extract event information from this poster.
                     Include venue, date, artists, and pricing.
                     Provide source grounding for each field.""",
            few_shot_examples=self._get_examples()
        )

        # Result includes extracted fields + source grounding
        return {
            "fields": result.extracted,
            "groundings": result.source_groundings,
            "confidence": result.confidence_scores
        }

    def _get_examples(self) -> List[Dict]:
        """Provide few-shot examples for better extraction."""
        return [
            {
                "input": "DJ Koze at Paradiso Amsterdam, March 15, €35",
                "output": {
                    "artist_names": ["DJ Koze"],
                    "venue_name": "Paradiso",
                    "city": "Amsterdam",
                    "event_date": "2024-03-15",
                    "price_min": 35.0
                }
            }
        ]
```

### Example: Hybrid Search Implementation

Combining semantic search with metadata filtering:

```python
# ai/tools/search.py
class HybridSearchTool:
    """Combine semantic search with metadata filtering."""

    def __init__(self, vector_store, metadata_store):
        self.vector_store = vector_store
        self.metadata_store = metadata_store

    async def search(self, query: str, filters: Dict = None) -> List[ContextDocument]:
        """Perform hybrid search with optional metadata filters."""

        # If filters provided, first filter by metadata
        if filters:
            # Query Firestore for matching document IDs
            doc_ids = await self.metadata_store.query(
                city=filters.get('city'),
                date_range=filters.get('date_range'),
                venue=filters.get('venue')
            )

            # Constrain vector search to these IDs
            vector_filter = {"doc_id": {"$in": doc_ids}}
        else:
            vector_filter = None

        # Generate query embedding
        query_embedding = await generate_embeddings(query)

        # Semantic search with optional filtering
        results = await self.vector_store.search(
            embedding=query_embedding,
            filter=vector_filter,
            top_k=10
        )

        return results
```

This architecture ensures maximum flexibility and iteration speed while maintaining clean separation of concerns.
