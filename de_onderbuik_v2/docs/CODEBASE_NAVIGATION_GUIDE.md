# De Onderbuik v2 - Codebase Navigation Guide for AI Agents

## 🎯 Purpose

This guide helps AI agents understand and navigate the De Onderbuik v2 codebase to make effective contributions.

## 🏗️ Architecture Overview

### System Design

```
User Input → CLI → API → Processing Pipeline → Database → Response
                         ↓
                    LLM Services (OpenRouter, Replicate)
```

### Core Components

1. **CLI Interface** (`de_onderbuik_cli.sh`)

   - Entry point for users
   - Interactive conversational interface
   - Image analysis and query processing

2. **API Layer** (`api/`)

   - FastAPI application
   - RESTful endpoints
   - Request routing and validation

3. **Processing Pipeline**

   - Image processing with deduplication
   - Query processing with intent detection
   - Entity enrichment workflows

4. **Storage**
   - Firestore for persistent data
   - Two collections: `raw_events` and `enriched_events`

## 📁 Directory Structure

```
de_onderbuik_v2/
├── api/                    # FastAPI application
│   ├── main.py            # Application entry point
│   ├── routes/            # API endpoints
│   │   └── router.py      # Main routing logic
│   └── settings.py        # API configuration
│
├── tools/                  # Atomic functional tools
│   ├── firestore_ops.py   # Database operations
│   ├── hash_ops.py        # Perceptual hashing
│   ├── image_ops.py       # Image processing
│   ├── query_builder.py   # Query construction
│   └── enriched_query.py  # Query execution
│
├── workflows/              # YAML workflow definitions
│   ├── image_processing.yaml
│   ├── query_processing.yaml
│   └── enrichment.yaml
│
├── agents/                 # Agent configurations
│   ├── image_processor.yaml
│   ├── query_processor.yaml
│   └── entity_enricher.yaml
│
├── prompts/               # LLM prompt templates
│   ├── multimodal_analysis.yaml
│   └── query_parsing.yaml
│
├── config/                # System configuration
│   ├── models.yaml        # Model configurations
│   ├── settings.yaml      # General settings
│   └── toolkits/          # Service configs
│
├── sdk/                   # Client SDKs
│   ├── conversational_cli.py  # Interactive CLI
│   └── python_client.py       # Python API client
│
├── utils/                 # Utility modules
│   ├── logging_config.py  # Structured logging
│   └── cost_tracker.py    # Cost monitoring
│
├── services/              # Service layer (to be added)
│   └── conversation_memory_poc.py  # Memory POC
│
├── scripts/               # Utility scripts
│   └── populate_enriched_events.py  # Data migration
│
└── tests/                 # Test suite
    └── test_basic_functionality.py
```

## 🔧 How to Add Components

### Adding a New Tool

1. **Create tool file** in `tools/` directory:

```python
# tools/my_new_tool.py
from typing import Dict, Optional

def my_tool_function(
    input_data: str,
    config: Dict,
    **kwargs
) -> Dict:
    """
    Tool description following functional pattern.

    Args:
        input_data: Description
        config: Configuration dict

    Returns:
        Dict with results
    """
    # Pure function implementation
    result = process_data(input_data)
    return {"success": True, "data": result}
```

2. **Register in workflow** (`workflows/my_workflow.yaml`):

```yaml
steps:
  - name: use_my_tool
    tool: my_new_tool.my_tool_function
    inputs:
      input_data: "${inputs.data}"
```

### Adding a New Workflow

Create YAML file in `workflows/`:

```yaml
# workflows/new_workflow.yaml
name: new_workflow
version: "1.0"
description: "Workflow description"

inputs:
  - name: user_input
    type: string
    required: true

outputs:
  result: "${steps.process.outputs.result}"

steps:
  - name: process
    tool: tools.my_tool
    inputs:
      data: "${inputs.user_input}"
```

### Adding a New Agent

Create YAML in `agents/`:

```yaml
# agents/new_agent.yaml
agent:
  name: New Agent
  version: "1.0"

  workflows:
    primary: new_workflow

  tools:
    - my_new_tool.my_tool_function

  config:
    max_retries: 3
    timeout: 30
```

### Updating Prompts

Edit or create YAML in `prompts/`:

```yaml
# prompts/new_prompt.yaml
prompt:
  name: new_analysis
  version: "1.0"

  template: |
    Analyze this data:
    {input_data}

    Provide structured output:
    - Key findings
    - Recommendations

  variables:
    - input_data

  examples:
    - input: "sample data"
      output: "sample response"
```

## 🚀 CLI Commands

### Start Interactive CLI

```bash
# From repository root
./de_onderbuik_cli.sh

# Or directly with Poetry
cd de_onderbuik_v2
poetry run python sdk/conversational_cli.py
```

### Start API Server

```bash
cd de_onderbuik_v2
poetry run uvicorn api.main:app --port 8000 --reload
```

### Process an Image

```bash
# In CLI
analyze ../images/poster.jpg

# Via API
curl -X POST http://localhost:8000/api/process \
  -F "file=@path/to/image.jpg"
```

### Query Events

```bash
# Natural language query
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "events in utrecht", "limit": 5}'
```

### Populate Database

```bash
cd de_onderbuik_v2
poetry run python scripts/populate_enriched_events.py
```

## 🧪 Testing

### Run All Tests

```bash
cd de_onderbuik_v2
poetry run pytest tests/ -v
```

### Test Specific Component

```bash
# Test image processing
poetry run pytest tests/test_image_ops.py -v

# Test with coverage
poetry run pytest tests/ --cov=tools --cov-report=term-missing
```

### Manual Testing Queries

Test these queries after starting the CLI:

1. **Image Analysis**:

   ```
   analyze ../images/2C743F47-0C29-4575-BEE1-035C3A250448_4_5005_c.jpeg
   ```

2. **Text Search** (works):

   ```
   LOOSE ENDS
   ```

3. **Structured Query** (needs indexes):

   ```
   events in utrecht
   events this weekend
   ```

4. **Follow-up** (currently broken):
   ```
   where is this event?
   tell me more
   ```

## 🔍 Key Files to Understand

### Entry Points

- `de_onderbuik_cli.sh` - Shell wrapper for CLI
- `api/main.py` - API application
- `sdk/conversational_cli.py` - Interactive CLI

### Core Logic

- `api/routes/router.py` - API endpoint handlers
- `tools/enriched_query.py` - Query processing
- `tools/image_ops.py` - Image analysis

### Configuration

- `.env` - Environment variables (API keys)
- `config/settings.yaml` - System settings
- `pyproject.toml` - Dependencies

## 🐛 Common Issues & Solutions

### "No events found"

```bash
# Populate the database
cd de_onderbuik_v2
poetry run python scripts/populate_enriched_events.py
```

### "Cannot connect to API"

```bash
# Ensure API is running on correct port
poetry run uvicorn api.main:app --port 8000
```

### "Query requires index"

```bash
# Structured queries need Firestore indexes
# Click the link in error message to create index
```

### "Service_summary KeyError"

```python
# Fixed in utils/cost_tracker.py
# Use .get() for safe dictionary access
summary.get('service_summary', {})
```

## 📊 Database Schema

### raw_events Collection

```json
{
  "perceptual_hash": "string",
  "event_data": {
    "extracted_data": {
      "event_name": "string",
      "date": "string",
      "venue": "string",
      "artists": ["array"],
      "price": "string"
    }
  },
  "created_at": "timestamp"
}
```

### enriched_events Collection

```json
{
  "event_name": "string",
  "event_date": "datetime",
  "venue_name": "string",
  "venue_city": "string",
  "artists": ["array"],
  "price_amount": "number",
  "search_text": "string",
  "raw_event_id": "string",
  "perceptual_hash": "string"
}
```

## 🔄 Development Workflow

1. **Make Changes**

   ```bash
   # Edit files
   vim tools/my_tool.py
   ```

2. **Test Locally**

   ```bash
   # Run tests
   poetry run pytest tests/test_my_tool.py
   ```

3. **Start Services**

   ```bash
   # Terminal 1: API
   poetry run uvicorn api.main:app --reload

   # Terminal 2: CLI
   ./de_onderbuik_cli.sh
   ```

4. **Verify Changes**
   - Test via CLI
   - Check API responses
   - Monitor logs

## 🎯 Quick Task Reference

### To fix query issues:

1. Check `tools/enriched_query.py`
2. Verify database has events: `scripts/populate_enriched_events.py`
3. Review `tools/query_builder.py` for intent detection

### To add conversation memory:

1. Implement in `services/conversation_memory.py`
2. Update `sdk/conversational_cli.py` to use memory
3. Add stateful endpoint in `api/routes/router.py`

### To improve image processing:

1. Update `tools/image_ops.py`
2. Modify `workflows/image_processing.yaml`
3. Test with images in `../images/`

## 📝 Environment Setup

```bash
# Required environment variables (.env file)
OPENROUTER_API_KEY=your_key
GOOGLE_CLOUD_PROJECT=project_id
GOOGLE_APPLICATION_CREDENTIALS=path/to/credentials.json

# Optional
REPLICATE_API_KEY=your_key
TAVILY_API_KEY=your_key
```

## 🔗 Related Documentation

- `docs/IMPLEMENTATION_PLAN.md` - Current priorities
- `docs/testing/TESTING_CHALLENGES.md` - Known test issues
- `IMPLEMENTATION_STATUS.md` - Project progress
- `DEDUPLICATION_FIX_SUMMARY.md` - Dedup implementation

## 💡 Tips for AI Agents

1. **Always test changes**: Run relevant tests after modifications
2. **Use functional patterns**: Keep tools as pure functions
3. **Check logs**: Enable debug logging for troubleshooting
4. **Verify database**: Ensure data exists before testing queries
5. **Read error messages**: They often contain solution hints
6. **Use POC code**: `services/conversation_memory_poc.py` shows patterns

## 🚨 Critical Files - Handle with Care

- `.env` - Never commit API keys
- `secrets/` - Contains credentials
- `api/routes/router.py` - Core routing logic
- `utils/cost_tracker.py` - Cost monitoring

This guide should help you navigate and contribute to the codebase effectively.
