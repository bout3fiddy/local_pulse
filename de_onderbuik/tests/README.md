# de_onderbuik V2 Test Suite

This directory contains comprehensive tests for the de_onderbuik V2 multi-agent orchestrator system.

## Test Organization

Tests are organized into clear categories for better maintainability and targeted execution:

```
tests/
├── unit/                           # Unit tests (fast, isolated)
│   ├── agent/                      # Agent component tests
│   │   ├── agents/                 # Individual agent tests
│   │   └── core/                   # Core agent system tests
│   ├── utils/                      # Utility function tests  
│   └── clients/                    # Client module tests
├── integration/                    # Integration tests (slower, multi-component)
│   ├── agents/                     # Agent integration tests
│   ├── enrichment/                 # Enrichment pipeline tests
│   ├── pipeline/                   # End-to-end pipeline tests
│   └── search/                     # Search functionality integration tests
│       ├── test_tavily_artist_searches.py
│       ├── test_enhanced_tavily_client.py
│       └── test_enhanced_tavily_basic.py
├── functional/                     # Functional tests (complete workflows)
│   └── test_multi_event_types.py  # Multi-event type support
└── demos/                          # Demonstration scripts
    ├── test_enrichment_demonstration.py
    └── inspect_processing_results.py
```

## Running Tests

### Using the Test Runner (Recommended)

The test runner provides organized test execution with clear output:

```bash
# Run specific test categories
python de_onderbuik/tests/run_tests.py unit           # Fast unit tests only
python de_onderbuik/tests/run_tests.py integration    # Integration tests
python de_onderbuik/tests/run_tests.py search         # Search-specific tests  
python de_onderbuik/tests/run_tests.py functional     # Complete workflows
python de_onderbuik/tests/run_tests.py demos          # Demo scripts
python de_onderbuik/tests/run_tests.py all            # All test categories

# Run tests matching a pattern
python de_onderbuik/tests/run_tests.py integration -k "tavily"
python de_onderbuik/tests/run_tests.py search -k "artist"
python de_onderbuik/tests/run_tests.py functional -k "sports"
```

### Direct Pytest Execution

```bash
# Run all tests
poetry run pytest de_onderbuik/tests/ -v

# Run specific directories
poetry run pytest de_onderbuik/tests/unit/ -v
poetry run pytest de_onderbuik/tests/integration/search/ -v
poetry run pytest de_onderbuik/tests/functional/ -v

# Run specific files
poetry run pytest de_onderbuik/tests/integration/search/test_tavily_artist_searches.py -v
```

### Direct Script Execution

```bash
# Run specific test scripts directly (useful for development)
poetry run python de_onderbuik/tests/integration/search/test_enhanced_tavily_basic.py
poetry run python de_onderbuik/tests/functional/test_multi_event_types.py
```

## Test Categories

### Unit Tests (`unit/`)
- **Fast execution** (< 1s per test)
- **No external dependencies** (APIs, databases)
- Test individual functions and classes in isolation
- Use mocks and fixtures for dependencies
- **Examples**: Agent message handling, utility functions, data transformations

### Integration Tests (`integration/`)  
- **Multi-component testing** 
- **May use real APIs** (with API keys)
- Test how components work together
- **Examples**: 
  - `search/` - Tavily API integration, query building, result processing
  - `agents/` - Agent orchestration, enrichment workflows
  - `pipeline/` - End-to-end enrichment pipelines

### Functional Tests (`functional/`)
- **Complete workflow testing**
- Test entire features end-to-end
- Verify real-world scenarios
- **Examples**:
  - Multi-event type support (music, sports, conferences)
  - Context-aware entity detection
  - Cross-domain enrichment workflows

### Demos (`demos/`)
- **Demonstration scripts**
- Show system capabilities
- Can be run independently
- Good for manual testing and showcasing features
- Generate detailed output for inspection

## Test Outputs

Test results are stored in organized directories:

```
tests/outputs/
├── enhanced_tavily/               # Enhanced search test results
│   ├── basic_enhanced_enrichment.json
│   ├── fallback_queries.json
│   └── multi_source_queries.json
├── multi_event_types/             # Multi-event type test results  
│   └── comprehensive_event_type_tests.json
├── tavily_searches/               # Basic search test results
│   ├── all_artists_comparison.json
│   ├── the_bug_club_searches.json
│   └── [artist]_searches.json
└── run_<timestamp>_<id>/          # Enrichment run results
    ├── raw_event.json
    ├── enriched_event.json
    ├── complete_metadata.json
    └── run_info.json
```

## Environment Variables

Several tests require API keys for real API testing:

```bash
export TAVILY_API_KEY=your_tavily_key      # For search tests (required)
export OPENROUTER_API_KEY=your_or_key      # For LLM-powered features (optional)
export REPLICATE_API_KEY=your_rep_key      # For image processing (optional)
```

Tests gracefully skip when API keys are not available, but for full functionality all keys are recommended.

## Key Test Features

### Search Integration Tests (`integration/search/`)
- **Tavily API Integration**: Test real search functionality with multiple artists
- **Enhanced Search Client**: Test LLM-powered query construction and result synthesis  
- **Multi-Source Queries**: Test domain-specific source targeting (Spotify, ESPN, LinkedIn, etc.)
- **Fallback Systems**: Verify system works without LLM dependencies

### Multi-Event Type Support (`functional/`)
- **Automatic Detection**: Test context-based entity type detection
- **Polymorphic Queries**: Verify different query strategies for music, sports, conferences, etc.
- **Domain-Specific Sources**: Test appropriate source targeting per event type
- **Cross-Domain Support**: Ensure system adapts from music-only to any event type

## Writing New Tests

### Naming Conventions
- Unit tests: `test_<component_name>.py`
- Integration tests: `test_<feature>_integration.py`  
- Functional tests: `test_<workflow_name>.py`

### Import Patterns
```python
import sys
from pathlib import Path

# Add project root to path (adjust parent levels based on location)
sys.path.append(str(Path(__file__).parent.parent.parent.parent))

# Import from de_onderbuik
from de_onderbuik.clients.search.tavily_client import TavilyClient
from de_onderbuik.agent.agents.enrichment_orchestrator import EnrichmentOrchestratorAgent
```

### Test Structure
```python
import pytest
import asyncio

@pytest.mark.asyncio
class TestFeatureName:
    
    @pytest.fixture
    def setup_data(self):
        """Setup test data and dependencies."""
        return {"key": "value"}
    
    async def test_basic_functionality(self, setup_data):
        """Test core functionality."""
        # Arrange
        # Act  
        # Assert
        assert result is not None
    
    async def test_error_handling(self, setup_data):
        """Test error conditions and edge cases."""
        # Test error scenarios
        pass
    
    async def test_integration_workflow(self, setup_data):
        """Test complete workflow integration."""
        # Test multi-step processes
        pass
```

### Best Practices
1. **Use descriptive test names** that explain what is being tested
2. **Include both positive and negative test cases**
3. **Test edge cases and error conditions**  
4. **Use fixtures for reusable test data**
5. **Keep tests independent** - no test should depend on another
6. **Mock external dependencies** in unit tests
7. **Use real APIs sparingly** in integration tests (respect rate limits)

## Test Development Workflow

1. **Start with unit tests** for new components
2. **Add integration tests** for component interactions  
3. **Create functional tests** for complete workflows
4. **Update documentation** and examples
5. **Run test suite** before committing changes

```bash
# Quick development cycle
python de_onderbuik/tests/run_tests.py unit -k "my_feature"
python de_onderbuik/tests/run_tests.py integration -k "my_feature"
python de_onderbuik/tests/run_tests.py all  # Full test suite
```