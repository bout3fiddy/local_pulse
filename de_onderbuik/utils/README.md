# Data Pipeline Infrastructure

This module provides the foundational data storage pipeline architecture for transforming raw event data into enriched, queryable event information through a structured Firestore collection hierarchy.

## Key Features

### 🔄 Flattened Data Structure

- All collections use flattened data structures instead of nested objects
- Simple field names are more intuitive for LLMs (e.g., `venue_name` vs `venue.name`)
- Direct field access improves query performance
- Reduces cognitive load for LLM reasoning

### 🔍 Perceptual Hash-Based Deduplication

- Tracks processed images by perceptual hash (`processed_images` collection)
- Tracks individual poster segments by perceptual hash (`poster_segments` collection)
- Prevents duplicate processing at both image and segment levels
- Stores phashes as indexed fields for fast similarity lookups

### 🎯 Polymorphic Event Models

- Base event model with common fields for all event types
- Category-specific models for `music`, `sports`, and `conference` events
- Automatic validation based on event category
- Extensible design for additional event types

### ⚡ Transaction Support

- Atomic operations for critical data updates
- Ensures data consistency across collections
- Rollback support for failed operations

## Collections

### 1. `raw_events`

Stores unprocessed event data extracted from images with metadata about extraction process and deduplication info.

### 2. `enriched_events`

Stores processed, enriched event data ready for querying with polymorphic structure based on category.

### 3. `processing_queue`

Manages async processing workflow with priority-based task scheduling.

### 4. `processed_images`

Tracks all processed images by perceptual hash for duplicate detection.

### 5. `poster_segments`

Tracks individual poster segments by perceptual hash for segment-level deduplication.

## Usage

```python
from de_onderbuik.utils.data_pipeline import DataPipelineManager, validate_enriched_event

# Initialize pipeline manager
pipeline = DataPipelineManager(project_id='your-gcp-project')

# Create raw event
raw_event_id = pipeline.create_raw_event(
    image_url='https://example.com/poster.jpg',
    extracted_data=[{'event': 'data'}],
    metadata={
        'image_phash': 'abc123',
        'model': 'google/gemini-2.5-flash-lite',
        'agent_id': 'agent_001'
    }
)

# Create enriched event
enriched_data = {
    'eventName': 'Summer Music Festival',
    'category': 'music',
    'startDate': datetime.now(),
    # ... other event data
}

# Validate before creating
validated_event = validate_enriched_event(enriched_data)
enriched_event_id = pipeline.create_enriched_event(raw_event_id, enriched_data)

# Atomic update
enriched_event_id = pipeline.atomic_enrichment_update(raw_event_id, enriched_data)
```

## Model Abstraction

All model references use OpenRouter identifiers:

- Store model as 'google/gemini-2.5-flash-lite' (OpenRouter format)
- Include 'model_provider' field (typically 'openrouter')
- Never hardcode specific model names

## Testing

The module includes comprehensive tests with >90% coverage:

```bash
poetry run pytest de_onderbuik/tests/unit/utils/test_data_pipeline.py --cov=de_onderbuik.utils.data_pipeline
```

## Architecture Benefits

1. **LLM-Friendly**: Flattened structure makes data easy for LLMs to query and understand
2. **Efficient**: Perceptual hash indexing enables fast duplicate detection
3. **Scalable**: Polymorphic design supports multiple event types
4. **Reliable**: Transaction support ensures data consistency
5. **Performant**: Optimized query patterns with proper indexing
