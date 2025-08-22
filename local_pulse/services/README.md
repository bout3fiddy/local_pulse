# Local Pulse Services

This directory contains the service layer components organized by functional domain. Services handle business logic, external API integrations, and data processing operations.

## 📁 Directory Structure

```
local_pulse/services/
├── __init__.py                 # Main service exports and backward compatibility
├── README.md                   # This documentation file
├── audit.md                   # Technical audit and code quality analysis
├── enrichment/                # Data enrichment pipeline services
│   ├── __init__.py
│   ├── enrichment_service.py   # Main enrichment orchestration service
│   ├── cache_service.py        # Firestore caching layer for venues/artists
│   └── query_generator.py      # AI-powered search query generation
├── analysis/                  # Computer vision and multimodal analysis
│   ├── __init__.py
│   ├── poster_detection.py     # Poster region detection using Grounding DINO
│   ├── multimodal_analysis.py  # LLM-based event data extraction from images
│   └── prompts.py              # Structured prompt templates for analysis
└── conversation/              # Conversational query processing
    ├── __init__.py
    ├── event_search.py         # Firestore event search with filters
    ├── query_parser.py         # Natural language query parsing
    └── responses.py            # Conversational response generation
```

## 🔧 Service Descriptions

### Enrichment Services (`enrichment/`)

The enrichment pipeline adds contextual information to extracted event data through web research and AI synthesis.

#### `enrichment_service.py`

- **Primary Function**: Orchestrates the complete enrichment pipeline using a Research → Synthesis model
- **External Dependencies**: Tavily API for web research, OpenRouter for LLM synthesis
- **Key Features**:
  - Language-agnostic query generation for global music scenes
  - Single API call optimization to reduce costs
  - Comprehensive JSON parsing with fallback mechanisms
- **Data Flow**: Takes raw event data → generates search queries → conducts research → synthesizes final enrichment data
- **Cost Control**: Cache-first approach prevents redundant API calls

#### `cache_service.py`

- **Primary Function**: Firestore-based caching layer for enrichment results
- **Collections Used**: `cached_venues`, `cached_artists`
- **Key Features**:
  - Stores venue addresses, artist genres, and social media links
  - Tracks enrichment status (success/not_found/pending)
  - Prevents duplicate API calls for the same entities
- **Performance Impact**: Eliminates repeated searches for previously processed or unfindable entities

#### `query_generator.py`

- **Primary Function**: AI-powered generation of culturally-aware search queries
- **Intelligence Features**:
  - Auto-detects cultural context from names and locations (Dutch, German, Japanese, etc.)
  - Generates multiple query strategies per entity in a single API call
  - Adapts search terms to local music scenes and platforms
- **Efficiency**: Replaces hardcoded query patterns with dynamic, context-aware generation

### Analysis Services (`analysis/`)

Computer vision and multimodal AI services for extracting structured data from poster images.

#### `poster_detection.py`

- **Primary Function**: Poster region detection in complex images
- **Technology**: Replicate's Grounding DINO model with language-based prompts
- **Key Features**:
  - Configurable confidence thresholds for detection accuracy
  - Bounding box validation and filtering
  - Graceful fallback to full image if no posters detected
- **Input/Output**: Full images with multiple objects → Cropped poster regions for analysis

#### `multimodal_analysis.py`

- **Primary Function**: Multimodal LLM analysis for event data extraction
- **Technology**: OpenRouter integration supporting multiple LLM providers (Gemini, Claude, GPT-4V)
- **Key Features**:
  - Structured prompt system with configurable templates
  - JSON schema validation for extracted data
  - Confidence scoring based on data completeness
  - Base64 image encoding with format optimization
- **Data Extraction**: Artist names, venue information, dates, times, prices, event descriptions

#### `prompts.py`

- **Primary Function**: Centralized prompt template management
- **Features**:
  - Master prompt template with year-aware date validation
  - Structured JSON schema definitions for consistent output
  - Template validation utilities
- **Integration**: Tightly coupled with multimodal analysis for consistent prompting

### Conversation Services (`conversation/`)

Natural language processing services for handling user queries and generating responses.

#### `event_search.py`

- **Primary Function**: Firestore event search with structured filters
- **Key Features**:
  - Date range filtering with timezone handling
  - Venue, artist, and keyword matching
  - Price range and free event filtering
  - Confidence-based result ranking
- **Search Strategy**: Retrieves more results than needed for client-side filtering due to Firestore query limitations

#### `query_parser.py`

- **Primary Function**: Natural language query parsing into structured filters
- **Parsing Capabilities**:
  - Date expressions ("this weekend", "next week", "tonight")
  - Venue name extraction with fuzzy matching
  - Artist name identification
  - Price range and free event detection
  - Music genre and event type classification
- **Output**: `QueryFilter` objects with structured search parameters

#### `responses.py`

- **Primary Function**: Conversational response generation for WhatsApp bot
- **Technology**: OpenRouter's Gemini 2.5 Flash Lite for natural language generation
- **Response Types**:
  - Poster analysis summaries
  - Event query responses
  - No-results fallback messages
- **Features**: Context-aware response generation based on user intent and available event data

## 🔄 Service Interaction Flow

```mermaid
graph TD
    A[Poster Image] --> B[poster_detection.py]
    B --> C[multimodal_analysis.py]
    C --> D[Event Data]
    D --> E[enrichment_service.py]
    E --> F[query_generator.py]
    E --> G[cache_service.py]
    F --> H[Tavily Research]
    G --> I[Firestore Cache]
    H --> J[OpenRouter Synthesis]

    K[User Query] --> L[query_parser.py]
    L --> M[event_search.py]
    M --> N[Firestore Database]
    N --> O[responses.py]
    O --> P[WhatsApp Response]
```

## 📊 Technical Specifications

### External API Dependencies

- **Tavily API**: Web research for venue and artist information
- **OpenRouter API**: LLM services for query generation and response synthesis
- **Replicate API**: Computer vision models for poster detection
- **Google Cloud Firestore**: Document database for caching and event storage

### Data Models

- **EventData**: Structured event information with validation
- **CachedVenue**: Venue enrichment data with address and metadata
- **CachedArtist**: Artist information with genres and social media links
- **QueryFilter**: Structured search parameters for event queries
- **EnrichmentResult**: Complete enrichment pipeline output

### Performance Characteristics

- **Service Count**: 7 core services across 3 domain areas
- **Code Base**: Approximately 2,500 lines of Python code
- **Language Support**: Multi-language query generation (Dutch, German, French, Japanese, English)
- **Test Coverage**: 25+ automated tests with organized fixture management
- **API Integration**: 4 external service dependencies with structured error handling

### Configuration Management

- Environment variable-based configuration through `settings`
- Configurable model parameters for computer vision (thresholds, prompts)
- Flexible LLM model selection through OpenRouter
- Firestore collection naming configuration

## 🎯 Usage Examples

### Enrichment Pipeline

```python
from local_pulse.services.enrichment.enrichment_service import run_enhanced_enrichment_pipeline

# Enrich event data with venue and artist information
result = await run_enhanced_enrichment_pipeline(event_data, doc_id)
print(f"Enriched {len(result.enriched_artists)} artists")
```

### Poster Analysis

```python
from local_pulse.services.analysis.poster_detection import detect_and_extract_posters
from local_pulse.services.analysis.multimodal_analysis import analyze_poster_complete

# Detect and analyze posters in image
posters = await detect_and_extract_posters(image, config)
event_data = await analyze_poster_complete(poster, config)
```

### Conversational Queries

```python
from local_pulse.services.conversation.query_parser import parse_conversational_query
from local_pulse.services.conversation.event_search import search_events_by_filters
from local_pulse.services.conversation.responses import generate_conversational_query_response

# Parse user query and search events
filters = parse_conversational_query("electronic music this weekend")
events = await search_events_by_filters(filters)
response = await generate_conversational_query_response(events, user_query)
```

### Cache Operations

```python
from local_pulse.services.enrichment.cache_service import get_cache_service

# Check cache before enrichment
cache_service = get_cache_service()
cached_artist = await cache_service.get_cached_artist("Artist Name")
if not cached_artist:
    # Proceed with enrichment
    pass
```

## 📚 Related Documentation

- **Product Overview**: `/docs/product_overview.md` - Complete system architecture and features
- **Technical Architecture**: `/docs/technical/architecture.md` - System design and component relationships
- **AI Stack Documentation**: `/docs/technical/ai-stack.md` - AI model configuration and usage
- **Service Audit**: `audit.md` - Technical code quality analysis and recommendations
