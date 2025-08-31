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
│   └── migrations/          # Data migrations
│       └── to_context.py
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
│   ├── migrate_data.py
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

class IngestionGraph:
    def __init__(self, storage: StorageInterface):
        """Dependency injection - storage implementation is provided."""
        self.storage = storage
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        workflow = StateGraph(IngestionState)

        # AI engineer focuses on graph logic, not storage details
        workflow.add_node("generate_context", self.generate_context_node)
        workflow.add_node("store_context", self.store_context_node)
        return workflow.compile()

    async def generate_context_node(self, state: IngestionState):
        # Pure AI logic - generate context from image
        pass

    async def store_context_node(self, state: IngestionState):
        # Uses interface, doesn't care about implementation
        await self.storage.store(state.context_document)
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
def chat(query: str):
    """CLI command - uses SDK, doesn't know about internals."""
    client = DeOnderbuikClient()

    with console.status("Thinking..."):
        response = client.chat(query)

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
    model: gpt-4-turbo-preview
    temperature: 0.3
    max_retries: 3

  conversation:
    model: gpt-4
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

    # Model configs
    embedding_model: str = "text-embedding-3-small"
    llm_model: str = "gpt-4-turbo-preview"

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

### Benefits of This Architecture

1. **Independent Development**: Each engineer works in their domain
2. **Easy Testing**: Mock implementations for every interface
3. **Fast Swapping**: Change storage/LLM providers via config
4. **Clear Boundaries**: Interfaces define contracts between domains
5. **Rapid Iteration**: Hot reload, mocks, and notebooks for quick testing
6. **Platform Integration**: Ready for LangChain/LangSmith monitoring
7. **Scalable**: Can split into microservices later if needed

### Example: Adding a New Storage Backend

A database engineer can add Qdrant support without touching any other code:

```python
# storage/vector/qdrant_adapter.py
from qdrant_client import QdrantClient
from core.interfaces.storage import StorageInterface

class QdrantAdapter(StorageInterface):
    """New storage backend - implements same interface."""

    async def store(self, doc: ContextDocument) -> str:
        # Qdrant-specific implementation
        pass

    async def search(self, embedding: List[float], top_k: int):
        # Qdrant-specific search
        pass

# Update dependency injection
# api/dependencies/injection.py
if os.getenv("STORAGE_BACKEND") == "qdrant":
    return QdrantAdapter()

# Done! No other code changes needed
```

This architecture ensures maximum flexibility and iteration speed while maintaining clean separation of concerns.
