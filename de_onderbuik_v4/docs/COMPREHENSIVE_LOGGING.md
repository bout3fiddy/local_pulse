# Comprehensive Logging System - De Onderbuik v4

## Overview

De Onderbuik v4 now features a comprehensive rich logging system that provides **absolute visibility** into every operation, API call, and data transformation in the system. This system captures full request/response details, enrichment before/after states, and complete operational context.

## Key Features

### 🎨 Rich Console Output

- Beautiful colored console output with emojis for quick visual parsing
- Rich tracebacks with local variables for debugging
- Performance indicators and timing information
- Context-aware formatting

### 📊 Structured JSON Logging

- Complete structured logs written to JSON files
- Full request/response payloads captured
- Before/after data states for enrichment processes
- Correlation ID tracking across all operations

### 🔗 Context Propagation

- Automatic correlation ID propagation
- Session and user ID tracking
- Cost context for budget monitoring
- Performance context for optimization

## Logging Architecture

### Centralized Configuration

```python
# Single initialization point
from de_onderbuik_v4.core.observability.logging_init import setup_application_logging
setup_application_logging()

# Use throughout application
from de_onderbuik_v4.core.observability import get_rich_logger
logger = get_rich_logger(__name__)
```

### Comprehensive API Logging

Every API call is logged with full details:

```python
# Outgoing API requests
ComprehensiveLogger.log_api_request(
    logger, "POST", "https://openrouter.ai/api/v1/chat/completions",
    headers={"Authorization": "Bearer ***", "Content-Type": "application/json"},
    payload=request_data  # Full request payload
)

# API responses
ComprehensiveLogger.log_api_response(
    logger, "POST", url, status_code, response_data, duration_ms, cost_usd
)
```

**What you see in logs:**

- Full request payload (sanitized for security)
- Complete response data
- Headers (with sensitive data masked)
- Timing and cost information
- Success/failure status

### Enrichment Process Logging

Every enrichment shows complete before/after states:

```python
ComprehensiveLogger.log_enrichment_process(
    logger, entity_name, entity_type, before_data, after_data,
    source, confidence, cost_usd
)
```

**What you see in logs:**

- Original entity data (BEFORE enrichment)
- Complete enriched data (AFTER enrichment)
- Fields added and changed
- Data source and confidence
- Cost and performance metrics

### Database Operation Logging

All database operations show queries and results:

```python
ComprehensiveLogger.log_database_query(
    logger, operation, collection, query, results, duration_ms, count
)
```

**What you see in logs:**

- Full query parameters
- Complete result sets (truncated for large data)
- Operation timing
- Record counts
- Collection metadata

### Job Processing Logging

Queue operations show complete job lifecycle:

```python
ComprehensiveLogger.log_job_processing(
    logger, job_id, job_type, payload, result, duration_ms, success
)
```

**What you see in logs:**

- Full job payload
- Complete processing results
- Worker assignments
- Processing timing
- Success/failure details

## Configuration

### Environment Variables

```bash
# Basic configuration
ENVIRONMENT=development
LOG_LEVEL=DEBUG
ENABLE_RICH_CONSOLE=true
ENABLE_JSON_LOGGING=true
LOG_FILE_PATH=./logs/de_onderbuik_v4.log

# Performance tracking
TRACK_PERFORMANCE=true
TRACK_COSTS=true
LOG_SLOW_OPERATIONS_MS=1000
LOG_EXPENSIVE_OPERATIONS_USD=0.01

# Rich console settings
RICH_CONSOLE_WIDTH=120
RICH_SHOW_TIME=true
RICH_SHOW_PATH=false
RICH_MARKUP=true
```

### Configuration File

Use `de_onderbuik_v4/config/logging.yaml` for detailed configuration:

```yaml
environments:
  development:
    log_level: DEBUG
    enable_rich_console: true
    track_performance: true
    log_slow_operations_ms: 500

  production:
    log_level: INFO
    enable_rich_console: false
    enable_json_file: true
    max_log_file_mb: 500
```

## Usage Examples

### Basic Logging

```python
from de_onderbuik_v4.core.observability import get_rich_logger

logger = get_rich_logger(__name__)
logger.info("Processing started", extra={"user_id": "123"})
logger.error("Operation failed", exc_info=True)
```

### Performance Tracking

```python
logger.log_performance("api_call", 1500)  # Logs timing with thresholds
logger.log_cost("openrouter_call", 0.025)  # Logs cost with thresholds
```

### API Call Logging

```python
# Log outgoing request
logger.log_api_call(
    service="openrouter",
    endpoint="/chat/completions",
    status_code=200,
    duration_ms=1500,
    cost_usd=0.001,
    request_data=request_payload,
    response_data=response_payload
)
```

### Database Operations

```python
logger.log_database_operation(
    operation="query",
    collection="events",
    duration_ms=150,
    count=5,
    query={"query_texts": ["jazz tonight"]},
    results=search_results
)
```

### Enrichment Tracking

```python
logger.log_enrichment(
    entity_name="Paradiso",
    entity_type="venue",
    before_data=original_data,
    after_data=enriched_data,
    source="google_places",
    confidence=0.95,
    cost_usd=0.017
)
```

### Context Management

```python
from de_onderbuik_v4.core.observability.rich_logger import LoggingContextManager

with LoggingContextManager(
    correlation_id="req-123",
    session_id="sess-456",
    user_id="user-789"
):
    logger.info("Operation with context")  # Automatically includes IDs
```

## Log Output Examples

### Console Output (Rich)

```
[09/15/25 17:21:10] INFO     🌐 📤 API Request: POST https://openrouter.ai/api/v1/chat/completions
                    INFO     🌐 📥 API Response: POST https://openrouter.ai/api/v1/chat/completions -> 200
                    INFO     🔍 Entity enriched: Paradiso (venue)
                    WARNING  ⚠️ Slow operation: enrichment took 2000.0ms
                    ERROR    ❌ Extraction failed
```

### JSON File Output

```json
{
  "timestamp": "2025-09-15T17:21:10.177276",
  "level": "INFO",
  "component": "de_onderbuik_v4.api.routes.organizer",
  "function": "ingest_content",
  "message": "🌐 Organizer ingestion request received",
  "correlation_id": "req-abc123",
  "session_id": "sess-def456",
  "user_id": "user-ghi789",
  "cost_usd": 0.001,
  "filename": "organizer.py",
  "line_number": 145,
  "api_direction": "incoming",
  "method": "POST",
  "payload": { "content": "Jazz concert...", "mode": "auto" },
  "payload_size": 1024
}
```

## Performance Impact

- **Rich Console**: 1-5ms overhead per log entry
- **JSON File**: <1ms overhead per log entry
- **Context Lookup**: <0.1ms per log entry
- **Memory**: ~10MB additional for rich console
- **Storage**: ~1MB per 1000 log entries

## Security Features

- **Sensitive Data Sanitization**: API keys, tokens, passwords masked
- **Payload Truncation**: Large payloads truncated for readability
- **Header Sanitization**: Authorization headers masked
- **Configurable Limits**: Adjustable truncation thresholds

## Monitoring Integration

The logging system provides metrics for:

- Request/response timing
- API call costs
- Error rates
- Performance bottlenecks
- Resource utilization

## Environment-Specific Behavior

### Development

- Rich console enabled with colors and emojis
- Full debug logging
- Performance tracking enabled
- Local file logging
- Rich tracebacks with locals

### Production

- Rich console disabled
- JSON file logging only
- INFO level and above
- Optimized for performance
- Log rotation enabled

### Testing

- Minimal logging (WARNING+)
- No file output
- Rich console for test debugging

## Component Coverage

The comprehensive logging system covers:

### ✅ API Layer

- All HTTP requests/responses
- File uploads with metadata
- Queue submissions
- Error handling

### ✅ Core Services

- OpenRouter API calls with full payloads
- ChromaDB operations with queries/results
- Queue operations with job details
- Cache operations with data

### ✅ Workers

- Job processing with before/after states
- Extraction with input/output data
- Enrichment with source data
- Performance timing

### ✅ External Providers

- Tavily research with query/results
- Google KG with entity data
- Google Places with venue details
- Circuit breaker state changes

## Troubleshooting

### Common Issues

1. **No logs appearing**: Check if `LoggerSetup.configure()` was called
2. **No colors**: Set `ENABLE_RICH_CONSOLE=true`
3. **No file output**: Check `LOG_FILE_PATH` and directory permissions
4. **Too verbose**: Increase `LOG_LEVEL` to `INFO` or `WARNING`
5. **Performance impact**: Disable `TRACK_PERFORMANCE` in production

### Debug Commands

```bash
# Test logging system
python de_onderbuik_v4/test_comprehensive_logging.py

# Check log file
tail -f logs/de_onderbuik_v4.log

# Verify configuration
python -c "from de_onderbuik_v4.core.observability.logging_init import get_logging_status; print(get_logging_status())"
```

## Best Practices

1. **Use correlation IDs**: Set them at request boundaries
2. **Include context**: Add relevant extra data to logs
3. **Log before/after**: Show data transformations
4. **Performance aware**: Use appropriate log levels
5. **Security conscious**: Never log sensitive data
6. **Structured data**: Use extra parameters for machine parsing

## Migration from Old Logging

Old code using `get_logger()` will continue to work, but for new code use:

```python
# Old (still works)
from de_onderbuik_v4.core.observability import get_logger
logger = get_logger(__name__)

# New (recommended)
from de_onderbuik_v4.core.observability import get_rich_logger
logger = get_rich_logger(__name__)
```

The new rich logger includes all the helper methods for comprehensive logging:

- `logger.log_performance()`
- `logger.log_cost()`
- `logger.log_api_call()`
- `logger.log_enrichment()`
- `logger.log_extraction()`
- `logger.log_cache()`
- `logger.log_user_interaction()`

## Summary

The comprehensive logging system provides **absolute visibility** into:

- 📤 **Every API request** with full payloads
- 📥 **Every API response** with complete data
- 🔍 **Every enrichment** with before/after states
- 🗄️ **Every database operation** with queries/results
- 📋 **Every queue operation** with job details
- ⚙️ **Every worker activity** with processing data
- 💰 **Every cost** with budget tracking
- ⏱️ **Every performance metric** with timing
- 🔗 **Every request correlation** across components

This enables comprehensive debugging, monitoring, cost optimization, and performance analysis across the entire De Onderbuik v4 system.
