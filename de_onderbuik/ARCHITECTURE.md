# De Onderbuik Architecture

## Overview
This document describes the restructured architecture of the search and enrichment system, organized following Clean Architecture and Domain-Driven Design principles.

## Directory Structure

```
de_onderbuik/
├── clients/                    # External Service Clients (Infrastructure Layer)
│   ├── api/                   # Pure API clients - HTTP communication only
│   │   ├── tavily_api.py      # Raw Tavily search API client
│   │   └── openrouter_api.py  # Raw OpenRouter LLM API client (future)
│   ├── llm/                   # LLM service clients
│   │   └── openrouter_client.py # OpenRouter client with domain logic
│   └── image/                 # Image processing service clients
│       ├── replicate_client.py
│       └── parsers.py
├── search/                    # Search Domain (Business Logic Layer)
│   ├── core/                  # Domain Core - types, builders, configuration
│   │   ├── domain_types.py    # Core domain models and data types
│   │   ├── builders.py        # Object builders with fluent APIs
│   │   └── query_strategies.py # Search query configuration
│   ├── services/              # Domain Services - business logic
│   │   ├── intelligent_query_builder.py  # LLM-powered query construction
│   │   ├── enhanced_search_service.py    # High-level search orchestration
│   │   └── enrichment_service.py         # Entity enrichment logic (future)
│   └── adapters/              # Adapters - integration between layers
│       └── tavily_adapter.py  # Tavily API -> Search domain adapter (future)
├── agent/                     # Agent System
│   ├── agents/               # Specific agent implementations
│   ├── core/                 # Agent framework core
│   └── enrichment/           # Enrichment strategies
└── utils/                     # Shared utilities
    ├── cache_manager.py
    └── data_pipeline.py
```

## Architectural Layers

### 1. **Clients Layer** (`clients/`)
**Purpose**: Infrastructure layer for external service communication
- **`api/`**: Pure HTTP clients with single responsibility
  - No business logic, domain concerns, or LLM integration
  - Just API communication with rate limiting, retries, etc.
- **`llm/`**: LLM-specific clients with minimal domain knowledge
- **`image/`**: Image processing service clients

### 2. **Search Domain** (`search/`)  
**Purpose**: Business logic layer for search and enrichment

#### **Core** (`search/core/`)
- **`domain_types.py`**: Core domain models (SearchResult, ArtistEnrichment, etc.)
- **`builders.py`**: Object builders with fluent APIs
- **`query_strategies.py`**: Query configuration and strategies

#### **Services** (`search/services/`)
- **`intelligent_query_builder.py`**: LLM-powered query construction service
- **`enhanced_search_service.py`**: High-level search orchestration service
- **`enrichment_service.py`**: Entity enrichment business logic (future)

#### **Adapters** (`search/adapters/`)
- Integration layer between API clients and domain services
- Transforms API responses to domain types
- Handles API-specific concerns vs. domain concerns

## Usage Patterns

### Basic Search (Direct API)
```python
from de_onderbuik.clients.api.tavily_api import TavilyClient

# For simple, direct API calls
client = TavilyClient(api_key)
results = await client.search_entity("Artist Name", "artist")
```

### Enhanced Search (Business Logic)
```python
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService

# For intelligent, multi-strategy enrichment
service = EnhancedSearchService(tavily_api_key, llm_client)
enrichment = await service.enrich_artist_comprehensive("Artist Name")
```

### Domain Object Construction
```python
from de_onderbuik.search.core.builders import build_enrichment_request

# Using fluent builders
request = (build_enrichment_request("Artist Name", "artist")
           .with_location("Amsterdam")  
           .with_goals("biography", "genres", "spotify")
           .build())
```

## Benefits of This Architecture

### **Clear Separation of Concerns**
- **API clients**: Just HTTP communication
- **Domain services**: Business logic and orchestration  
- **Core types**: Domain models and configuration
- **Adapters**: Integration between layers

### **Dependency Direction**
- Domain services depend on API clients (not vice versa)
- Core domain has no external dependencies
- Easy to test and mock dependencies

### **Scalability**
- Easy to add new search providers via adapters
- Easy to add new domain services
- Clear extension points for new functionality

### **Maintainability**  
- Each component has single responsibility
- Easy to understand what each file does
- Clear boundaries between concerns

## Migration Path

For backwards compatibility, the old structure still works via import aliases:
```python
# Old imports still work
from de_onderbuik.clients.search import TavilyClient, EnhancedTavilyClient

# But new imports are preferred
from de_onderbuik.clients.api.tavily_api import TavilyClient
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService
```

## Future Extensions

1. **New Search Providers**: Add to `clients/api/` and create adapters in `search/adapters/`
2. **New Domain Services**: Add to `search/services/` 
3. **New Entity Types**: Extend `search/core/domain_types.py` and builders
4. **Caching Layer**: Add to `search/adapters/` as a decorator pattern
5. **Search Analytics**: Add as a service in `search/services/`