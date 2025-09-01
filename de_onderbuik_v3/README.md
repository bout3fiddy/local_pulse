# De Onderbuik v3 - Hybrid Context-First Architecture

This directory contains the De Onderbuik v3 implementation featuring a hybrid context-first architecture with Pinecone vector database integration and progressive enrichment capabilities.

## Quick Start

### 1. Install Dependencies

```bash
poetry install
```

### 2. Set Up Environment Variables

You need to set up your `.env` file in the root directory with the following variables:

```bash
# Required - OpenRouter API for LLM and embeddings
OPENROUTER_API_KEY=your_openrouter_api_key_here

# Required - Pinecone Vector Database
PINECONE_API_KEY=your_pinecone_api_key_here
PINECONE_INDEX_NAME=contexts
PINECONE_NAMESPACE=dev  # Options: dev, staging, prod
```

### 3. Initialize Pinecone

```bash
# Initialize Pinecone index for development
poetry run python scripts/init_pinecone.py --environment dev

# For production (use with caution)
poetry run python scripts/init_pinecone.py --environment prod --force
```

### 4. Validate Setup

```bash
# Basic validation
poetry run python scripts/validate_pinecone_setup.py --environment dev

# With performance benchmarks
poetry run python scripts/validate_pinecone_setup.py --environment dev --benchmark
```

## API Key Setup Instructions

### OpenRouter API Key

1. Go to [OpenRouter](https://openrouter.ai/)
2. Sign up and navigate to API Keys
3. Create a new key with appropriate rate limits
4. Estimated cost: $0.02 per 1M embedding tokens

### Pinecone API Key

1. Go to [Pinecone](https://pinecone.io/)
2. Sign up for free tier (1M vectors, 2 pods)
3. Create a new project
4. Generate API key from dashboard
5. Note: Use serverless for development, dedicated pods for production

## Architecture

### Core Components

- **Vector Database**: Pinecone with 768-dimensional embeddings
- **Embedding Model**: Configurable via OpenRouter (see settings.py)
- **Configuration**: Pydantic Settings with environment variable loading
- **Logging**: Structured logging with correlation IDs

### Directory Structure

```
de_onderbuik_v3/
├── core/                    # Core domain models and interfaces
│   ├── models/             # Data models (ContextDocument, MetadataDocument)
│   ├── interfaces/         # Abstract interfaces (StorageInterface, etc.)
│   ├── config/            # Configuration and logging setup
│   └── schemas/           # JSON schemas for validation
├── storage/               # Storage implementations
│   ├── vector/           # Vector DB adapters (Pinecone, mock)
│   ├── document/         # Document storage (Firestore, mock)
│   └── embeddings/       # Embedding services (OpenRouter, mock)
└── tests/                # Test suite (moved to root/tests/)
```

## Configuration

The system uses Pydantic Settings for type-safe configuration management:

- **Required**: `OPENROUTER_API_KEY`, `PINECONE_API_KEY`
- **Optional**: Model configuration, performance tuning, feature flags
- **Validation**: Automatic validation on startup with clear error messages

## Implemented Phases

### Phase 1: Foundation ✅

- Can store and retrieve a ContextDocument
- Can generate embeddings for any text
- Storage interfaces are swappable
- Configuration validates on startup
- All connections have health checks
- Structured logging is operational
- Can switch between mock and real storage

### Phase 2: Hybrid Extraction ✅

- Parallel narrative generation and metadata extraction
- High-quality context generation optimized for search
- Structured metadata extraction with grounding
- Validation and quality control

### Phase 3: Ingestion Graph ✅

- LangGraph-based ingestion pipeline
- Parallel processing with internal optimization
- Deduplication and error handling
- Background job queueing

### Phase 4: Enrichment Pipeline ✅

- Background worker for progressive enhancement
- Entity extraction and validation
- Tavily web search integration
- LLM synthesis of findings
- Multi-level caching (Memory/Redis/Firestore)
- Cost management and rate limiting
- Optimistic locking for concurrent updates

## Enrichment Pipeline (Phase 4)

### Configuration

Add these environment variables for enrichment:

```bash
# Tavily API for web search
TAVILY_API_KEY=your_tavily_api_key_here

# Optional: Redis for distributed caching
REDIS_URL=redis://localhost:6379

# Cost limits (USD)
DAILY_BUDGET=10.0
HOURLY_BUDGET=1.0
```

### Running the Enrichment Worker

```bash
# Start a single worker
poetry run python -m de_onderbuik_v3.workers.enrichment.worker

# Or programmatically
from de_onderbuik_v3.workers.enrichment import EnrichmentWorker

worker = EnrichmentWorker(settings)
await worker.start()
```

### Enrichment Features

- **Progressive Enhancement**: Enriches contexts over multiple rounds
- **Entity Recognition**: Extracts venues, artists, organizers, sponsors
- **Web Search**: Uses Tavily for structured information gathering
- **Smart Synthesis**: LLM-based synthesis maintaining narrative flow
- **Cost Control**: Strict budget enforcement with hourly/daily limits
- **Rate Limiting**: Respects API rate limits with automatic backoff
- **Caching**: Three-tier cache (Memory → Redis → Firestore)

### Cost Management

The system enforces strict cost controls:

- Default: $10/day, $1/hour
- Per-operation cost tracking
- Automatic pause when limits reached
- Detailed cost analytics

### API Rate Limits

Built-in rate limiting for:

- Tavily: 60/min, 1000/hour
- OpenRouter: 100/min, 5000/hour
- Google APIs: 60/min, 3600/hour

## Next Steps

1. **Phase 5**: Conversation Graph with Hybrid Search
2. **Deployment**: Production deployment with monitoring
3. **Optimization**: Performance tuning and cost optimization

## Troubleshooting

### Common Issues

1. **Import Errors**: Make sure to run all Python commands with `poetry run`
2. **API Key Errors**: Verify your `.env` file is in the root directory
3. **Pinecone Errors**: Check that your API key has the correct permissions
4. **Dimension Errors**: Ensure vector dimensions match your embedding model

### Getting Help

Check the logs for detailed error messages with correlation IDs for debugging.
