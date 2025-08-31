# De Onderbuik v2 - Testing Challenges and Coverage Analysis

## ⚠️ UPDATE: Production Issues Found (December 2024)

Live testing has revealed critical production issues that were not caught by unit tests:

1. **De-duplication Failure**: Perceptual hash caching system not working
2. **Query Pipeline Broken**: All queries fail with NoneType errors
3. **Firestore Async Issues**: Database operations using incorrect async patterns

These issues highlight the gap between unit test coverage and actual system functionality.

## Overview

This document analyzes the specific challenges in achieving comprehensive test coverage for the De Onderbuik v2 system and provides insights into why certain components are difficult to test effectively.

## Current Coverage Status (52% Overall)

### 🟢 Well-Covered Components (80%+)

- **Core System** (`de_onderbuik_v2.py`): 100%
- **Schemas** (`schemas/agent_schemas.py`): 99%
- **Storage Operations** (`tools/storage_ops.py`): 100%
- **Utilities** (`utils/dttm.py`, `utils/logging_config.py`): 100%
- **Enhanced Logging** (`utils/enhanced_logging.py`): 86%
- **Prompt Validation** (`prompts/validation.py`): 87%

### 🟡 Moderately Covered Components (50-80%)

- **API Routes** (`api/routes/router.py`): 61%
- **Cost Tracking** (`utils/cost_tracker.py`): 72%
- **Query Processing** (`tools/enriched_query.py`): 74%
- **Entity Recognition** (`tools/entity_recognition.py`): 71%
- **SDK Python Client** (`sdk/python_client.py`): 79%

### 🔴 Low Coverage Components (<50%)

- **CLI Client** (`sdk/cli_client.py`): 16%
- **Conversational CLI** (`sdk/conversational_cli.py`): 12%
- **Image Operations** (`tools/image_ops.py`): 49%
- **API Prompts Routes** (`api/routes/prompts.py`): 34%

## Key Testing Challenges

### 1. **Async/Await Complexity**

**Challenge**: Many core functions are asynchronous, making testing complex.

**Examples**:

```python
# tools/enriched_query.py - Lines 352-373 (uncovered)
async def query_enriched_events(
    user_query: str,
    intent: dict,
    db_client: firestore.AsyncClient,
    vector_client: Optional[aiplatform.MatchingEngineIndexEndpoint],
    embedding_generator: Callable,
    cost_tracker: CostTracker,
    request_id: str
) -> dict:  # Returns dict, not list as tests expect
```

**Issues**:

- Functions return complex dictionaries instead of simple lists
- Async mocking requires careful setup of `AsyncMock` objects
- Database clients need proper async iterator mocking

**Solutions Applied**:

- Used `pytest.mark.asyncio` decorators
- Implemented proper `AsyncMock` for database operations
- Created realistic async generators for streaming operations

### 2. **External API Dependencies**

**Challenge**: Heavy reliance on external services makes testing difficult.

**Affected Components**:

- **OpenRouter API** (LLM calls)
- **Tavily API** (web search)
- **Replicate API** (image processing)
- **Google Firestore** (database)
- **Google Vertex AI** (vector search)

**Specific Issues**:

```python
# tools/image_ops.py - Lines 125-173 (uncovered)
async def detect_posters_replicate(image_data: bytes) -> List[Dict]:
    # Calls external Replicate API
    # Difficult to mock without actual API responses
```

**Testing Strategy**:

- Mock external API responses with realistic data
- Use dependency injection for API clients
- Create test fixtures with expected response formats

### 3. **Complex Data Structures and Transformations**

**Challenge**: Functions work with nested dictionaries and complex data transformations.

**Example from `tools/storage_ops.py`**:

```python
# Sample event data structure (deeply nested)
sample_event_data = {
    'entities': [{'name': 'Test Artist', 'role': 'performer', 'type': 'PERSON'}],
    'event': {'name': 'Test Event', 'date': datetime(2025, 8, 30)},
    'venue': {'coordinates': {'lat': 52.3676, 'lng': 4.8831}},
    'pricing': {'type': 'paid', 'amount': 25.0, 'currency': 'EUR'}
}
```

**Issues**:

- Tests fail when expected data structure doesn't match actual implementation
- String concatenation for embeddings produces different results than expected
- Date formatting varies between test expectations and actual code

### 4. **CLI and Interactive Components**

**Challenge**: CLI tools are inherently difficult to test comprehensively.

**Problematic Areas**:

```python
# sdk/cli_client.py - Lines 44-59 (uncovered)
@click.group()
@click.option('--api-url', default='http://localhost:8000')
@click.option('--verbose', '-v', is_flag=True)
def cli(ctx, api_url, api_key, timeout, verbose):
    # Click commands require special testing setup
```

**Issues**:

- Click commands need `CliRunner` for testing
- Interactive prompts are hard to simulate
- Rich formatting and console output testing is complex
- Error handling in CLI context differs from programmatic usage

### 5. **Database Integration Complexity**

**Challenge**: Firestore async operations with complex query patterns.

**Example**:

```python
# tools/firestore_ops.py - Lines 140-152 (uncovered)
async for doc in query.limit(limit).stream():
    doc_data = doc.to_dict()
    results.append(doc_data)
```

**Issues**:

- `async for` loops require proper async iterator mocking
- Firestore `SERVER_TIMESTAMP` and document references need special handling
- Query chaining (`.where().limit().stream()`) is complex to mock
- Transaction handling and error recovery scenarios

### 6. **Cost Tracking Integration**

**Challenge**: Cost tracking is deeply integrated but uses external pricing APIs.

**Example**:

```python
# utils/cost_tracker.py - Lines 185-204 (uncovered)
async def fetch_openrouter_pricing(self) -> bool:
    # Fetches real-time pricing from OpenRouter API
    # Pricing data changes, making tests brittle
```

**Issues**:

- Real-time pricing data makes tests non-deterministic
- Cost calculations depend on external rate updates
- Integration with multiple service providers (OpenRouter, Tavily, etc.)

## Specific Module Analysis

### API Routes (`api/routes/router.py` - 61% coverage)

**Uncovered Areas**:

- Error handling middleware (Lines 180-223)
- File upload processing (Lines 528-566)
- Metrics endpoint formatting (Lines 610-686)

**Why Challenging**:

- Requires FastAPI test client setup
- File upload simulation is complex
- Error scenarios need careful exception mocking

### Image Operations (`tools/image_ops.py` - 49% coverage)

**Uncovered Areas**:

- Replicate API integration (Lines 125-173)
- Image preprocessing (Lines 209-291)
- Format validation (Lines 347-400)

**Why Challenging**:

- Requires actual image data for testing
- External API calls to Replicate
- Binary data handling and validation

### CLI Components (16-12% coverage)

**Uncovered Areas**:

- Command parsing and execution
- Interactive prompts and user input
- Rich formatting and console output

**Why Challenging**:

- Click framework testing complexity
- User interaction simulation
- Console output validation

## Testing Strategy Improvements

### 1. **Mock Strategy Enhancement**

```python
# Better async mocking pattern
@pytest.fixture
async def mock_firestore_client():
    client = AsyncMock()
    # Properly configure async iterators
    mock_stream = AsyncMock()
    mock_stream.__aiter__.return_value = iter([mock_doc1, mock_doc2])
    client.collection.return_value.where.return_value.limit.return_value.stream.return_value = mock_stream
    return client
```

### 2. **Integration Test Approach**

- Use test databases (Firestore emulator)
- Mock external APIs with realistic response data
- Test complete workflows end-to-end

### 3. **Fixture-Based Testing**

```python
# Comprehensive test fixtures
@pytest.fixture
def realistic_event_data():
    return {
        "event_name": "Electronic Music Festival",
        "description": "Annual electronic music festival in Amsterdam",
        "event_date": "2025-08-30",
        "venue_name": "Paradiso",
        # ... complete realistic data structure
    }
```

## Recommendations

### Immediate Actions

1. **Focus on High-Impact Modules**: Prioritize API routes and image operations
2. **Improve Async Testing**: Better async mock patterns and fixtures
3. **External API Mocking**: Create comprehensive mock responses for all external services
4. **CLI Testing**: Implement proper Click command testing with `CliRunner`

### Long-term Strategy

1. **Test Database**: Set up Firestore emulator for integration tests
2. **Contract Testing**: Verify external API integrations with contract tests
3. **Performance Testing**: Add load testing for async operations
4. **Error Scenario Coverage**: Comprehensive error handling tests

### Coverage Goals by Module

- **API Routes**: Target 85% (from 61%)
- **Image Operations**: Target 75% (from 49%)
- **CLI Components**: Target 60% (from 12-16%) - CLI inherently harder to test
- **Overall Project**: Target 70% (from 52%) - Realistic given CLI complexity

## Conclusion

The main challenges in achieving high test coverage stem from:

1. **Architectural Complexity**: Async operations, external dependencies, and complex data flows
2. **External Integrations**: Multiple APIs and services that are difficult to mock realistically
3. **CLI Nature**: Interactive components that don't lend themselves to traditional unit testing
4. **Data Complexity**: Nested structures and transformations that require careful test data setup

The current 52% coverage represents solid progress, with critical business logic well-covered. The remaining gaps are primarily in integration points and CLI components, which are inherently more challenging to test comprehensively.

**Focus should be on improving coverage of core business logic (API routes, image processing) while accepting that CLI components will have naturally lower coverage due to their interactive nature.**
