# Test Organization Guide

This document explains the organized test structure for Local Pulse project.

## Directory Structure

```
tests/
├── README.md                 # This file
├── conftest.py              # Centralized test configuration
├── data/                    # Test data (gitignored)
│   ├── chromadb/           # ChromaDB test databases
│   │   ├── basic.sqlite3
│   │   ├── comprehensive.sqlite3
│   │   ├── comprehensive2.sqlite3
│   │   ├── comprehensive3.sqlite3
│   │   ├── simple2.sqlite3
│   │   ├── main.sqlite3
│   │   └── vector_data/    # Vector data directories
│   ├── fixtures/           # Test fixtures and sample data
│   └── samples/            # Sample files for testing
├── fixtures/               # Pytest fixtures
├── integration/            # Integration tests
│   ├── test_algorithm_validation.py      # Core algorithm validation
│   ├── test_content_ingestion.py         # Content ingestion pipeline
│   ├── test_extraction_validation.py     # Extraction accuracy validation
│   ├── test_legacy_extraction.py         # Legacy extraction system
│   ├── test_multilevel_caching.py        # Multi-tier cache integration
│   ├── test_organizer_endpoints.py       # Event organizer API endpoints
│   ├── test_poster_processing.py         # Poster extraction pipeline
│   ├── test_query_processing.py          # Query classification & processing
│   ├── test_search_algorithms.py         # Search & merge algorithms
│   └── test_venue_enrichment.py          # Venue enrichment pipeline
├── ui/                     # UI and web interface tests
│   ├── test_async_job_management.py      # Async job UI management
│   ├── test_dynamic_interactions.py      # HTMX dynamic interactions
│   ├── test_input_sanitization.py        # Input security & sanitization
│   └── test_template_architecture.py     # Template structure & performance
└── unit/                   # Unit tests
    ├── cache/              # Cache system tests
    │   ├── test_multilevel_management.py  # Multi-tier cache management
    │   ├── test_redis_scan_safety.py      # Redis SCAN vs KEYS safety
    │   └── test_sha256_keying.py          # SHA256-based cache keys
    ├── core/               # Core functionality tests
    │   └── test_document_models.py        # Document model validation
    ├── database/           # Database layer tests
    │   ├── test_client_operations.py      # ChromaDB client operations
    │   └── test_foundation_layer.py       # Database foundation layer
    ├── extraction/         # Extraction layer tests
    │   └── test_pattern_matching.py       # Pattern matching algorithms
    ├── queue/              # Queue system tests
    │   └── test_job_lifecycle.py          # Job lifecycle management
    └── storage/            # Storage layer tests
        └── test_vector_operations.py      # Vector storage operations
```

## Test Categories

### Unit Tests (`unit/`)

- **Database**: ChromaDB client, foundation layer, connection management
- **Storage**: Vector operations, document storage, search functionality
- **Queue**: Job lifecycle, queue operations, worker management
- **Extraction**: Pattern matching, text processing algorithms
- **Cache**: Multi-level caching, key generation, Redis safety
- **Core**: Document models, validation, business logic
- Run with: `pytest tests/unit/`

### Integration Tests (`integration/`)

- **Algorithm Validation**: Core search and merge algorithms
- **Content Ingestion**: Full content processing pipeline
- **Extraction Validation**: Extraction accuracy and performance
- **Legacy Extraction**: Backward compatibility testing
- **Multilevel Caching**: Cache tier integration and promotion
- **Organizer Endpoints**: Event organizer API integration
- **Poster Processing**: Image extraction and processing
- **Query Processing**: Query classification and routing
- **Search Algorithms**: Semantic search and result merging
- **Venue Enrichment**: External API enrichment pipeline
- Run with: `pytest tests/integration/`

### UI Tests (`ui/`)

- **Async Job Management**: Background job UI interactions
- **Dynamic Interactions**: HTMX real-time functionality
- **Input Sanitization**: Security and XSS prevention
- **Template Architecture**: Template structure and performance
- Run with: `pytest tests/ui/`

## Test Data Management

### ChromaDB Databases

All test databases are stored in `tests/data/chromadb/`:

- `basic.sqlite3` - Basic test data
- `comprehensive.sqlite3` - Full feature test data
- `main.sqlite3` - Main development database
- Vector data stored in UUID-named directories

### Fixtures and Samples

- `tests/data/fixtures/` - Reusable test fixtures
- `tests/data/samples/` - Sample files (images, documents)

## Running Tests

### All Tests

```bash
poetry run pytest
```

### Specific Categories

```bash
# Unit tests by component
poetry run pytest tests/unit/database/        # Database layer tests
poetry run pytest tests/unit/storage/         # Storage operations tests
poetry run pytest tests/unit/queue/           # Queue system tests
poetry run pytest tests/unit/extraction/      # Extraction algorithms tests

# Integration tests by functionality
poetry run pytest tests/integration/test_organizer_endpoints.py    # API endpoints
poetry run pytest tests/integration/test_venue_enrichment.py       # Enrichment pipeline
poetry run pytest tests/integration/test_query_processing.py       # Query processing

# UI tests by component
poetry run pytest tests/ui/test_dynamic_interactions.py            # HTMX functionality
poetry run pytest tests/ui/test_input_sanitization.py              # Security tests

# By marker
poetry run pytest -m chromadb                 # ChromaDB-related tests
poetry run pytest -m "not slow"               # Fast tests only
```

### With Coverage

```bash
poetry run pytest --cov=de_onderbuik_v4 --cov-report=html
```

## Test Markers

Tests are marked with the following markers:

- `@pytest.mark.unit` - Unit tests
- `@pytest.mark.integration` - Integration tests
- `@pytest.mark.slow` - Slow running tests
- `@pytest.mark.chromadb` - Requires ChromaDB
- `@pytest.mark.requires_api` - Requires API access
- `@pytest.mark.requires_db` - Requires database

## Configuration

### Test Environment

- Test configuration in `conftest.py`
- Environment variables set automatically
- Isolated test databases created per test

### Cleanup

- Automatic cleanup after each test
- Temporary files removed
- Test artifacts cleaned up

## Adding New Tests

1. **Unit Tests**: Add to appropriate subdirectory in `tests/unit/`
2. **Integration Tests**: Add to `tests/integration/`
3. **UI Tests**: Add to `tests/ui/`

### Test File Naming

- Use `test_*.py` pattern
- Descriptive names: `test_chromadb_foundation.py`
- Group related tests in same file

### Test Data

- Use fixtures from `conftest.py`
- Add test data to `tests/data/` subdirectories
- Use temporary directories for isolated tests

## Example Test Structure

```python
"""Test module docstring with purpose and scope."""

import pytest
from unittest.mock import Mock

# Use centralized fixtures
def test_something(test_chromadb_dir):
    """Test with access to test data directory."""
    assert test_chromadb_dir.exists()

@pytest.mark.chromadb
async def test_chromadb_feature(temp_chromadb_dir):
    """Test requiring ChromaDB with isolated database."""
    # Test implementation
    pass

@pytest.mark.slow
def test_performance_feature():
    """Slow test marked appropriately."""
    # Performance test implementation
    pass
```

## Migration Notes

The following changes were made to organize the test structure:

1. **Consolidated Test Databases**: All `test_*` directories were consolidated into `tests/data/chromadb/`
2. **Updated .gitignore**: Added patterns to ignore test databases and temporary files
3. **Centralized Configuration**: Created `conftest.py` with common fixtures
4. **Moved Standalone Tests**: Moved `test_langextract_*.py` to `tests/integration/`
5. **Clean Repository Root**: Removed scattered test directories

This organization provides:

- ✅ Clean repository root
- ✅ Centralized test data management
- ✅ Proper test isolation
- ✅ Consistent test configuration
- ✅ Easy test discovery and execution
