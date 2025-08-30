## Agent App

This repo contains the code for a production-grade agentic system built with:

1. A Streamlit UI
2. A FastAPI server
3. A Postgres database with the PgVector extension.

You can run the agent app in 2 environments:

1. A development environment running locally on docker
2. A production environment running on AWS ECS

## Test Suite Issues and Solutions

### Current Test Coverage: 64%

Target: 80%+ coverage with all tests passing

### Issues and Solutions

#### 1. Missing Type Import in Integration Tests

**Issue**: `NameError: name 'Optional' is not defined` in `tests/integration/workflows/test_image_workflow.py`
**Solution**: Add missing import `from typing import Optional` at the top of the file

#### 2. API Endpoint Tests Failing (404 errors)

**Issue**: All API endpoint tests return 404 because routes are not properly configured
**Solutions**:

- Add root endpoint handler in `api/main.py` or create a new router
- Add health endpoint at root level, not just under `/v1/health`
- Update test expectations to match actual route structure (`/v1/health` instead of `/health`)
- Add missing `/api/v1/` prefix to prompt routes or update tests accordingly

#### 3. CostTracker Initialization Requires Logger

**Issue**: `CostTracker.__init__()` missing required positional argument: 'logger'
**Solution**: Update all test instantiations to provide a mock logger: `CostTracker(logger=Mock())`

#### 4. Async Mock Issues in Firestore Tests

**Issue**: `TypeError: object Mock can't be used in 'await' expression`
**Solutions**:

- Replace `Mock()` with `AsyncMock()` for all async operations
- Properly configure `__aiter__` for async iterators: `mock_stream.__aiter__.return_value = iter([])`
- Use `side_effect` for async document operations instead of `return_value`

#### 5. passes_filters Function Logic Issues

**Issue**: Function returns `True` when it should return `False` for missing required fields
**Solution**: Update `passes_filters` in `tools/query_builder.py` to return `False` when required filter fields are missing from document

#### 6. Image Operations Function Signatures

**Issue**: `compress_image_for_api` returns bytes instead of PIL Image, `resize_image_for_processing` has wrong parameters
**Solutions**:

- Update test expectations to match actual return types
- Use correct parameter names: `resize_image_for_processing(image, max_size=(800, 600))`
- Update `validate_image_format` to return dict with `is_valid` key

#### 7. Entity Aggregation Return Structure

**Issue**: `aggregate_poster_analyses` returns different keys than expected
**Solution**: Update tests to expect `aggregated_entities` and `processing_summary` instead of `entities` and `confidence_score`

#### 8. Query Result Structure

**Issue**: `query_enriched_events` returns dict with metadata, not just list of results
**Solution**: Update test assertions to check `results['results']` instead of expecting list directly

#### 9. Mock Configuration for Integration Tests

**Issue**: Integration tests fail due to incomplete mock setups
**Solutions**:

- Create proper mock database clients with all required async methods
- Configure mock embeddings and vector clients with realistic responses
- Add proper error handling mocks for resilience testing

#### 10. Missing API Route Implementations

**Issue**: Prompt management routes referenced but not fully implemented
**Solutions**:

- Import PromptLoader, PromptValidator, ABTestManager from correct modules
- Implement missing endpoint handlers in `api/routes/prompts.py`
- Add proper request/response models for API endpoints

## Setup

1. [Install uv](https://docs.astral.sh/uv/#getting-started) for managing the python environment.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

2. Create a virtual environment and install dependencies:

```sh
./scripts/dev_setup.sh
```

3. Activate virtual environment

```
source .venv/bin/activate
```

## Run application locally using docker

1. Install [docker desktop](https://www.docker.com/products/docker-desktop)

2. Export API keys

Required: Set the `OPENAI_API_KEY` environment variable using

```sh
export OPENAI_API_KEY=***
```

> You may use any supported model provider, just need to update the respective Agent, Team or Workflow.

3. Start the workspace:

```sh
ag ws up
```

- This will run 3 containers:
  - Streamlit on [localhost:8501](http://localhost:8501)
  - FastAPI on [localhost:8000](http://localhost:8000/docs)
  - Postgres on [localhost:5432](http://localhost:5432)
- Open [localhost:8501](http://localhost:8501) to view the Streamlit App.
- Open [localhost:8000/docs](http://localhost:8000/docs) to view the FastAPI docs.

4. Stop the workspace using:

```sh
ag ws down
```

## More Information

Learn more about this application and how to customize it in the project documentation.
