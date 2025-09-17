# Local Pulse - Event Analysis and Research Platform

A comprehensive platform for event poster analysis, entity extraction, and web research capabilities.

## Features

### Tavily Web Research Integration

The platform includes a powerful Tavily API integration for web search and information retrieval:

- **Standalone Utility**: Simple command-line interface for web searches
- **Comprehensive API**: Full access to Tavily's AI-powered search capabilities
- **Rich Results**: Get structured data including AI-generated summaries, related images, and follow-up questions
- **Error Handling**: Robust error handling with detailed logging
- **Performance Tracking**: Built-in response time measurement and monitoring

## Quick Start

### Prerequisites

- Python 3.9+
- Poetry for dependency management
- Tavily API key (get one at [tavily.com](https://tavily.com/))

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd local_pulse

# Install dependencies
poetry install

# Set up environment variables
cp .env.example .env
# Edit .env and add your TAVILY_API_KEY
```

### Using Tavily Extractor

#### Command Line Interface

```bash
# Interactive mode
poetry run python de_onderbuik/tavily_extractor.py

# Direct query
poetry run python de_onderbuik/tavily_extractor.py "Python web scraping best practices"
```

#### Programmatic Usage

```python
from de_onderbuik.tavily_extractor import TavilyExtractor

# Initialize with API key from environment
extractor = TavilyExtractor()

# Or provide API key directly
extractor = TavilyExtractor(api_key="your_api_key_here")

# Search for information
results = extractor.extract_information("machine learning trends 2024")

# Access results
print(f"AI Summary: {results['answer']}")
print(f"Found {len(results['results'])} sources")
for result in results['results']:
    print(f"- {result['title']}: {result['url']}")

# Get concise context for a topic
context = extractor.get_search_context("artificial intelligence ethics")
print(f"Context: {context}")
```

#### Response Structure

The Tavily extractor returns structured data:

```python
{
    "query": "your search query",
    "answer": "AI-generated summary of findings",
    "results": [
        {
            "title": "Article Title",
            "url": "https://example.com/article",
            "content": "Article excerpt...",
            "score": 0.95,
            "published_date": "2024-01-15"
        }
    ],
    "images": ["https://example.com/image1.jpg"],
    "follow_up_questions": ["Related question 1", "Related question 2"],
    "response_time": 2.14
}
```

## Development

### Running Tests

```bash
# Run all tests
poetry run pytest

# Run Tavily extractor tests specifically
poetry run pytest tests/test_tavily_extractor.py -v

# Run with coverage
poetry run pytest --cov=de_onderbuik tests/
```

### Code Quality

The project follows strict code quality standards:

- **Type Hints**: All functions include comprehensive type annotations
- **Documentation**: Extensive docstrings using Epytext format
- **Error Handling**: Comprehensive error handling with structured logging
- **Testing**: 80%+ test coverage with unit, integration, and edge case tests
- **Linting**: Clean code with no linting errors (ruff, black, isort)

### Architecture

The Tavily extractor follows the project's architectural principles:

- **Functional Design**: Simple, pure functions over complex OOP patterns
- **Single Responsibility**: Each function has one clear purpose
- **Comprehensive Logging**: Detailed logging for debugging and monitoring
- **Graceful Degradation**: Handles failures without crashing
- **Performance Monitoring**: Built-in timing and performance tracking

## Environment Variables

Create a `.env` file in the project root with:

```bash
# Tavily API Configuration
TAVILY_API_KEY=your_tavily_api_key_here
```

## API Limits and Costs

Tavily API usage depends on your plan:

- Free tier: Limited requests per month
- Paid plans: Higher rate limits and request quotas
- Response times: Typically 1-3 seconds per query
- Memory usage: ~1-5MB per request

## Error Handling

The extractor provides detailed error information:

- `TavilyConfigurationError`: API key or client setup issues
- `TavilyAPIError`: Network or API service failures
- Comprehensive logging with structured error context
- Graceful degradation for non-critical failures

## Contributing

1. Follow the coding standards defined in `docs/SYSTEM_PROMPT.md`
2. Write comprehensive tests for new functionality
3. Update documentation for any API changes
4. Ensure all tests pass and no linting errors

## License

MIT License - see LICENSE file for details.
