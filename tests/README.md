# Local Pulse Test Suite

This directory contains the complete test suite for Local Pulse, organized by functionality and test type.

## 📁 Directory Structure

```
tests/
├── conftest.py                 # Global test configuration and fixtures
├── pytest.ini                 # Pytest configuration
├── run_tests.py               # Test runner script
├── README.md                  # This file
│
├── unit/                      # Unit tests (fast, isolated)
│   ├── app/                   # App-level unit tests
│   │   └── test_app.py
│   ├── services/              # Service layer unit tests
│   │   ├── test_conversational_responses.py
│   │   ├── test_query_parser.py
│   │   ├── test_event_search.py
│   │   ├── test_object_detection.py
│   │   └── test_multimodal_processing.py
│   ├── utils/                 # Utility function tests
│   └── scripts/               # CLI script tests
│       ├── test_identify_posters.py
│       └── test_infer.py
│
├── integration/               # Integration tests (may require external services)
│   ├── conversational/       # Conversational feature integration
│   │   ├── test_conversational_integration.py
│   │   └── test_end_to_end_conversational.py
│   ├── whatsapp/             # WhatsApp integration tests
│   └── pipeline/             # End-to-end pipeline tests
│       ├── test_e2e_pipeline.py
│       └── test_run_pipeline.py
│
└── fixtures/                  # Test data and fixtures
    ├── sample_data.py         # Sample event data and API responses
    └── images/                # Test images for processing
        ├── *.JPG
        └── *.jpg
```

## 🏃 Running Tests

### Quick Start

```bash
# Run all tests
poetry run python tests/run_tests.py

# Run only unit tests (fast)
poetry run python tests/run_tests.py --unit

# Run only integration tests
poetry run python tests/run_tests.py --integration

# Run with coverage report
poetry run python tests/run_tests.py --coverage
```

### Test Categories

#### Unit Tests

Fast, isolated tests that don't require external services:

```bash
poetry run python tests/run_tests.py --unit
```

#### Integration Tests

Tests that may require external services or complex setup:

```bash
poetry run python tests/run_tests.py --integration
```

#### Feature-Specific Tests

```bash
# Conversational features
poetry run python tests/run_tests.py --conversational

# Pipeline processing
poetry run python tests/run_tests.py --pipeline

# WhatsApp integration
poetry run python tests/run_tests.py --whatsapp
```

#### Performance-Oriented Testing

```bash
# Fast tests only (exclude slow, API, and DB tests)
poetry run python tests/run_tests.py --fast

# Parallel execution
poetry run python tests/run_tests.py --parallel 4

# Skip API-dependent tests
poetry run python tests/run_tests.py --no-api
```

### Using Standard Pytest

```bash
# Run all tests
poetry run pytest tests/

# Run specific test file
poetry run pytest tests/unit/services/test_query_parser.py

# Run with markers
poetry run pytest -m "unit and not slow"

# Run with coverage
poetry run pytest --cov=local_pulse --cov-report=html
```

## 🏷️ Test Markers

Tests are automatically marked based on their location and content:

- `unit`: Unit tests (in `tests/unit/`)
- `integration`: Integration tests (in `tests/integration/`)
- `slow`: Slow-running tests
- `requires_api`: Tests requiring external API access
- `requires_db`: Tests requiring database access
- `conversational`: Conversational feature tests
- `whatsapp`: WhatsApp integration tests
- `pipeline`: Pipeline processing tests

### Using Markers

```bash
# Run only unit tests
poetry run pytest -m unit

# Run fast tests only
poetry run pytest -m "not slow and not requires_api"

# Run conversational tests
poetry run pytest -m conversational

# Combine markers
poetry run pytest -m "unit and not requires_api"
```

## 🧪 Test Types

### Unit Tests (`tests/unit/`)

- **Purpose**: Test individual functions and classes in isolation
- **Speed**: Fast (< 1 second per test)
- **Dependencies**: Minimal, use mocks for external services
- **Examples**: Query parsing, response formatting, utility functions

### Integration Tests (`tests/integration/`)

- **Purpose**: Test component interactions and workflows
- **Speed**: Moderate to slow (1-30 seconds per test)
- **Dependencies**: May require external services (mocked or real)
- **Examples**: WhatsApp webhook handling, end-to-end conversational flow

## 📊 Coverage Reports

Generate coverage reports to see test coverage:

```bash
# Terminal coverage report
poetry run python tests/run_tests.py --coverage

# HTML coverage report
poetry run python tests/run_tests.py --coverage --html-report

# View HTML report
open tests/coverage_html/index.html
```

## 🔧 Test Configuration

### Global Configuration (`conftest.py`)

- Shared fixtures available to all tests
- Mock objects for external services
- Sample data and test utilities
- Pytest markers and collection configuration

### Pytest Configuration (`pytest.ini`)

- Test discovery patterns
- Default command-line options
- Marker definitions
- Warning filters

### Environment Variables

Tests use mock environment variables by default. For integration tests that require real services, set:

```bash
export OPENROUTER_API_KEY="your-key"
export REPLICATE_API_KEY="your-key"
export GCP_PROJECT_ID="your-project"
# ... etc
```

## 🚀 Best Practices

### Writing Tests

1. **Unit tests**: Focus on single responsibility, use mocks
2. **Integration tests**: Test realistic scenarios, minimal mocking
3. **Use fixtures**: Leverage shared fixtures from `conftest.py`
4. **Clear naming**: Test names should describe what they test
5. **Arrange-Act-Assert**: Structure tests clearly

### Test Data

- Use fixtures from `tests/fixtures/sample_data.py`
- Add new sample data to fixtures for reuse
- Keep test data realistic but minimal

### Mocking

- Mock external services (APIs, databases) in unit tests
- Use real services sparingly in integration tests
- Prefer `unittest.mock` over other mocking libraries

### Performance

- Keep unit tests fast (< 1 second each)
- Mark slow tests with `@pytest.mark.slow`
- Use parallel execution for large test suites

## 📈 Continuous Integration

The test suite is designed for CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Run Fast Tests
  run: poetry run python tests/run_tests.py --fast

- name: Run Full Test Suite
  run: poetry run python tests/run_tests.py --coverage

- name: Upload Coverage
  uses: codecov/codecov-action@v3
```

## 🛠️ Troubleshooting

### Common Issues

1. **Import errors**: Ensure you're running tests from the project root
2. **Missing fixtures**: Check that `conftest.py` is properly configured
3. **Slow tests**: Use `--fast` flag or run specific test categories
4. **API failures**: Use `--no-api` flag or check API keys

### Debug Mode

```bash
# Run with verbose output and debugging
poetry run pytest -v --tb=long --capture=no

# Run single test with debugging
poetry run pytest tests/unit/services/test_query_parser.py::TestQueryParser::test_specific_function -v -s
```

## 📝 Adding New Tests

1. **Determine test type**: Unit vs Integration
2. **Choose appropriate directory**: Based on functionality
3. **Use existing fixtures**: Leverage `conftest.py` and `fixtures/`
4. **Add appropriate markers**: For categorization
5. **Update this README**: If adding new test categories

### Example Test Structure

```python
"""
Test module for new functionality.
"""

import pytest
from unittest.mock import patch, MagicMock

# Import what you're testing
from local_pulse.services.new_service import new_function

class TestNewService:
    """Test new service functionality."""

    def test_new_function_success(self, sample_event_data):
        """Test successful function execution."""
        # Arrange
        expected_result = "expected"

        # Act
        result = new_function(sample_event_data)

        # Assert
        assert result == expected_result

    @pytest.mark.slow
    def test_new_function_slow(self):
        """Test that takes a long time."""
        # ... slow test logic

    @pytest.mark.requires_api
    @patch('local_pulse.services.new_service.external_api_call')
    def test_new_function_with_api(self, mock_api):
        """Test function that requires external API."""
        # ... test with mocked API
```

---

For more information about the Local Pulse project, see the main [README.md](../README.md).
