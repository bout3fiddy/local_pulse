# DE_ONDERBUIK V2: Agno Workflows Architecture

## Executive Summary

This document outlines the transformation of the existing `de_onderbuik` static agent system into a simplified, event-driven architecture using Agno Workflows v2. The current system suffers from over-engineering, hardcoded agents, and poor separation of concerns. The proposed architecture leverages Agno's built-in toolkits, atomic tool design, and intelligent workflow orchestration while preserving existing intelligent caching mechanisms.

**Key Transformation Goals:**
- Replace complex agent code with simple YAML workflow definitions
- Use Agno's built-in OpenRouter, Replicate, Tavily, and SerpAPI toolkits
- Preserve existing intelligent caching (perceptual hashing, duplicate prevention)
- Design atomic, pure tools without service encapsulation
- Enable hot-reloadable prompts and instant iteration
- Implement proper workflow-driven caching and database operations

## Current Architecture Analysis

### Critical Issues Identified

**1. Over-Engineering & Complexity**
- `ImageProcessingAgent`: 850 lines of complex state management
- `EnrichmentOrchestratorAgent`: 1,235 lines of orchestration logic
- Custom API clients: 2,100+ lines wrapping external services
- **Total**: 5,385+ lines for what should be simple workflow definitions

**2. Poor Separation of Concerns**
- Agents encapsulate external services in custom classes
- Business logic mixed with API client code
- Caching logic embedded within agent implementations
- No clear boundaries between workflow orchestration and tool execution

**3. Hardcoded Agent Dependencies**
- Static agent definitions prevent dynamic workflow composition
- Tight coupling between agents and external service implementations
- Difficult to test, modify, or extend individual components

### Current Workflow Analysis

The existing system implements three core workflows:

**Image Processing Pipeline:**
1. Image validation and perceptual hash generation
2. Duplicate detection using UnifiedHashManager - **if duplicate found, serve enriched result directly**
3. If new image: Replicate Grounding DINO poster detection + segmentation + Gemini 2.5 Flash Lite multimodal analysis (single sub-workflow)
4. Cache raw event JSON **only if new/unique**
5. Check if enrichment needed for new events

**Enrichment Pipeline:**
1. **Only runs for NEW raw events** to prevent excessive costs
2. Entity recognition and extraction
3. Web search using Tavily/SerpAPI
4. LLM synthesis of enrichment data
5. Enriched event storage and caching

**User Query Pipeline:**
1. Natural language query parsing using QueryBuilderAgent
2. Firestore query generation and execution
3. Event retrieval and response formatting

## Agno Transformation Strategy

### Built-in Toolkit Integration

**OpenRouter Toolkit** (Built-in with Prompt Caching)
```yaml
toolkit: openrouter
config:
  api_key: ${OPENROUTER_API_KEY}
  model: "google/gemini-2.5-flash-lite"
  prompt_caching: true
  max_tokens: 800
  temperature: 0.3
```

**Replicate Toolkit** (Built-in)
```yaml
toolkit: replicate
config:
  api_token: ${REPLICATE_API_KEY}
  model: "adirik/grounding-dino"
  confidence_threshold: 0.3
```

**Tavily Toolkit** (Built-in)
```yaml
toolkit: tavily
config:
  api_key: ${TAVILY_API_KEY}
  max_results: 5
  search_depth: "advanced"
```

**SerpAPI Toolkit** (Built-in)
```yaml
toolkit: serpapi
config:
  api_key: ${SERP_API_KEY}
  engine: "google"
  location: "Netherlands"
```

### Atomic Tool Design

**Firestore Operations Toolkit** (Custom - Minimal)
```python
# Atomic functions for database operations
def store_raw_event(event_data: dict, perceptual_hash: str) -> dict:
    """Store raw event with duplicate checking"""
    
def get_enriched_event(event_id: str) -> dict:
    """Retrieve enriched event by ID"""
    
def query_events(filters: dict) -> list:
    """Query events collection with filters"""
```

**Perceptual Hashing Toolkit** (Custom - Minimal)
```python
# Preserve existing intelligent caching mechanisms
def generate_perceptual_hash(image_path: str) -> str:
    """Generate perceptual hash using existing hash_manager.py logic"""
    
def check_duplicate_image(phash: str) -> dict:
    """Check for duplicate using UnifiedHashManager"""
    
def store_image_hash(phash: str, event_id: str) -> None:
    """Store hash relationship"""
```

**Image Processing Toolkit** (Custom - Minimal)
```python
# Simple PIL-based operations
def crop_image_region(image_path: str, bbox: list) -> str:
    """Crop image region using PIL"""
    
def validate_image_format(image_path: str) -> dict:
    """Validate image format and dimensions"""
```

## Event-Driven Design

### Event Topics

```yaml
events:
  image_processing:
    - image.submitted
    - duplicate.detected
    - posters.detected
    - analysis.completed
    - raw_event.stored
    
  enrichment:
    - enrichment.requested  # Only for NEW events
    - web_search.completed
    - enrichment.completed
    
  query_processing:
    - query.received
    - query.parsed
    - events.retrieved
    - response.formatted
```

### Event Schemas

```yaml
schemas:
  image_submitted:
    image_path: string
    user_id: string
    timestamp: datetime
    
  duplicate_detected:
    perceptual_hash: string
    original_event_id: string
    enriched_event: object  # Serve directly
    
  posters_detected:
    image_path: string
    regions: array
    detection_source: enum[api, cache, duplicate]
    
  raw_event_stored:
    raw_event: object
    is_new_event: boolean  # Critical for enrichment routing
    event_id: string
```

## Workflow Definitions

### Image Processing Workflow

```yaml
name: image_processing_workflow
version: "1.0"
description: "Process poster images with intelligent caching"

steps:
  - name: validate_image
    tool: image_ops.validate_image_format
    inputs:
      image_path: ${event.image_path}
    
  - name: generate_hash
    tool: hash_ops.generate_perceptual_hash
    inputs:
      image_path: ${event.image_path}
    
  - name: check_duplicate
    tool: hash_ops.check_duplicate_image
    inputs:
      phash: ${steps.generate_hash.output.phash}
    
  # CRITICAL: If duplicate found, serve enriched result directly
  - name: route_duplicate
    type: condition
    condition: ${steps.check_duplicate.output.is_duplicate}
    if_true: serve_enriched_result
    if_false: detect_and_analyze

  - name: serve_enriched_result
    tool: firestore_ops.get_enriched_event
    inputs:
      event_id: ${steps.check_duplicate.output.original_event_id}
    outputs:
      final_result: ${output.enriched_event}
    
  # Sub-workflow: Detection + Segmentation + Analysis as single unit
  - name: detect_and_analyze
    type: sequential
    steps:
      - name: detect_posters
        toolkit: replicate
        tool: run_model
        inputs:
          model: "adirik/grounding-dino"
          image: ${event.image_path}
          text_prompt: "poster"
      
      - name: crop_regions
        tool: image_ops.crop_image_region
        inputs:
          image_path: ${event.image_path}
          regions: ${steps.detect_posters.output.regions}
      
      - name: analyze_multimodal
        toolkit: openrouter
        tool: chat_completion
        inputs:
          model: "google/gemini-2.5-flash-lite"
          messages:
            - role: system
              content: ${prompts.multimodal_analysis.system}
            - role: user
              content: ${prompts.multimodal_analysis.user}
              images: ${steps.crop_regions.output.cropped_images}
    
  - name: store_raw_event
    tool: firestore_ops.store_raw_event
    inputs:
      event_data: ${steps.detect_and_analyze.output.analyze_multimodal.parsed_event}
      perceptual_hash: ${steps.generate_hash.output.phash}
    
  # CRITICAL: Only enrich if NEW event to prevent bankruptcy
  - name: route_enrichment
    type: condition
    condition: ${steps.store_raw_event.output.is_new_event}
    if_true: trigger_enrichment
    if_false: serve_raw_result

outputs:
  event_data: ${steps.detect_and_analyze.output.analyze_multimodal.parsed_event}
  needs_enrichment: ${steps.store_raw_event.output.is_new_event}
```

### Enrichment Workflow

```yaml
name: enrichment_workflow
version: "1.0"
description: "Enrich ONLY new raw events with web search data"

triggers:
  - event: raw_event.stored
    condition: ${event.is_new_event}  # CRITICAL: Only new events

steps:
  - name: extract_entities
    toolkit: openrouter
    tool: chat_completion
    inputs:
      model: "google/gemini-2.5-flash-lite"
      messages:
        - role: system
          content: ${prompts.entity_extraction.system}
        - role: user
          content: ${event.raw_event_data}
  
  - name: search_enrichment
    type: parallel
    steps:
      - name: tavily_search
        toolkit: tavily
        tool: search
        inputs:
          query: "${steps.extract_entities.output.venue_name} ${steps.extract_entities.output.artist_names}"
          
      - name: serpapi_search
        toolkit: serpapi
        tool: search
        inputs:
          q: "${steps.extract_entities.output.venue_name} venue ${steps.extract_entities.output.artist_names}"
  
  - name: synthesize_enrichment
    toolkit: openrouter
    tool: chat_completion
    inputs:
      model: "google/gemini-2.5-flash-lite"
      messages:
        - role: system
          content: ${prompts.enrichment_synthesis.system}
        - role: user
          content: |
            Raw Event: ${event.raw_event_data}
            Search Results: ${steps.search_enrichment.output}
  
  - name: store_enriched_event
    tool: firestore_ops.store_enriched_event
    inputs:
      enriched_data: ${steps.synthesize_enrichment.output.enriched_event}
      raw_event_id: ${event.raw_event_id}

outputs:
  enriched_event: ${steps.synthesize_enrichment.output.enriched_event}
```

### User Query Workflow

```yaml
name: query_processing_workflow
version: "1.0"
description: "Process user queries and retrieve events"

steps:
  - name: parse_query
    toolkit: openrouter
    tool: chat_completion
    inputs:
      model: "google/gemini-2.5-flash-lite"
      messages:
        - role: system
          content: ${prompts.query_parsing.system}
        - role: user
          content: ${event.user_query}
  
  - name: query_firestore
    tool: firestore_ops.query_events
    inputs:
      collection: "enriched_events"
      filters: ${steps.parse_query.output.filters}
      order_by: ${steps.parse_query.output.order_by}
      limit: ${steps.parse_query.output.limit}
  
  - name: format_response
    toolkit: openrouter
    tool: chat_completion
    inputs:
      model: "google/gemini-2.5-flash-lite"
      messages:
        - role: system
          content: ${prompts.response_formatting.system}
        - role: user
          content: |
            User Query: ${event.user_query}
            Found Events: ${steps.query_firestore.output.events}

outputs:
  formatted_response: ${steps.format_response.output.response}
  event_count: ${steps.query_firestore.output.count}
```

## Agent Definitions

### Minimal Agno Agent Configuration

```yaml
agents:
  image_processor:
    name: "Image Processing Agent"
    description: "Processes poster images with intelligent caching"
    workflows:
      - image_processing_workflow
    toolkits:
      - openrouter
      - replicate
    tools:
      - image_ops
      - hash_ops
      - firestore_ops
    
  enrichment_agent:
    name: "Enrichment Agent"
    description: "Enriches NEW raw events with web search data"
    workflows:
      - enrichment_workflow
    toolkits:
      - openrouter
      - tavily
      - serpapi
    tools:
      - firestore_ops
    
  query_agent:
    name: "Query Processing Agent"
    description: "Processes user queries and retrieves events"
    workflows:
      - query_processing_workflow
    toolkits:
      - openrouter
    tools:
      - firestore_ops
```

## Hot-Reloadable Configuration

### Versioned Prompts

```yaml
prompts:
  multimodal_analysis:
    version: "1.2"
    system: |
      You are an expert at extracting structured event information from poster images.
      Extract event details in JSON format with high accuracy.
    user: |
      Analyze this poster image and extract event information including:
      - Event name and description
      - Date and time
      - Venue name
      - Artist names
      - Pricing information
      - Event category (music, sports, conference)
      
  entity_extraction:
    version: "1.1"
    system: |
      Extract key entities from raw event data for enrichment purposes.
      Focus on venue names, artist names, and searchable terms.
      
  enrichment_synthesis:
    version: "1.0"
    system: |
      Synthesize web search results into structured enrichment data.
      Combine venue and artist information with the original event data.
      
  query_parsing:
    version: "1.3"
    system: |
      Parse natural language queries into structured Firestore query parameters.
      Support date ranges, location filters, price ranges, and category filters.
      
  response_formatting:
    version: "1.1"
    system: |
      Format event search results into natural, conversational responses.
      Include relevant event details and helpful context.
```

### Configuration Management

```yaml
config:
  caching:
    ttl_seconds: 3600
    enable_perceptual_hashing: true
    
  processing:
    max_concurrent_enrichments: 3
    timeout_seconds: 30
    retry_attempts: 2
    
  models:
    multimodal: "google/gemini-2.5-flash-lite"
    synthesis: "google/gemini-2.5-flash-lite"
    query_builder: "google/gemini-2.5-flash-lite"
    
  detection:
    confidence_threshold: 0.3
    max_regions_per_image: 5
```

## Directory Structure

```
./de_onderbuik_v2/
├── workflows/                    # Agno workflow definitions
│   ├── image_processing.yaml
│   ├── enrichment.yaml
│   └── query_processing.yaml
├── tools/                        # Custom atomic tools
│   ├── firestore_ops.py         # Database operations
│   ├── hash_ops.py              # Perceptual hashing
│   └── image_ops.py             # Image processing utilities
├── config/                       # Agent and workflow configuration
│   ├── agents.yaml              # Agent configurations
│   └── workflows.yaml          # Workflow configurations
├── prompts/                      # Versioned prompt templates
│   ├── multimodal_analysis.yaml
│   ├── entity_extraction.yaml
│   ├── enrichment_synthesis.yaml
│   ├── query_parsing.yaml
│   └── response_formatting.yaml
└── tests/                        # Test suite
    ├── workflows/
    ├── tools/
    └── integration/
