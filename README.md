# De Onderbuik (Formerly Local Pulse)

AI-powered event poster analysis system that extracts structured event information from images.

## Installation

```bash
git clone <repository-url>
cd local_pulse
poetry install
```

## Setup

Create a `.env` file with required API keys:

```bash
OPENROUTER_API_KEY=your-openrouter-key
REPLICATE_API_KEY=your-replicate-key
TAVILY_API_KEY=your-tavily-key
GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account.json
```

## Usage

### Command Line Interface

Process images through the complete pipeline:

```bash
# Process a single image
poetry run python de_onderbuik_cli.py image "./images/poster.jpg"

# Process with verbose output
poetry run python de_onderbuik_cli.py --verbose image "./images/poster.jpg"

# System health check
poetry run python de_onderbuik_cli.py health
```

### Legacy Pipeline Scripts

```bash
# End-to-end pipeline (legacy)
poetry run python e2e_pipeline.py "./images/poster.jpg"

# Poster detection only
poetry run python scripts/identify_posters.py "./images/poster.jpg"

# Multimodal analysis only
poetry run python scripts/infer.py "./images/poster.jpg"
```

## Architecture

The system uses a modular agent-based architecture:

### Static Agents (Rule-based)

- **DataRetrievalAgent**: Firestore queries and data fetching
- **QueryBuilderAgent**: Natural language to structured query parsing
- **EntityRecognitionAgent**: Pattern-based entity extraction
- **EnrichmentQualityAssessmentAgent**: Rule-based quality scoring

### Dynamic Agents (LLM-powered)

- **ImageProcessingAgent**: Computer vision and multimodal analysis
- **EnrichmentOrchestratorAgent**: LLM-powered entity enrichment
- **SmartEnrichmentOrchestratorAgent**: Intelligent enrichment with caching
- **LLMResponseFormatterAgent**: Context-aware response generation

## Features

- **Image Processing**: Poster detection and segmentation using Replicate
- **Multimodal Analysis**: Event extraction using OpenRouter LLMs
- **Entity Enrichment**: Web search and LLM synthesis for venue/artist data
- **Smart Caching**: Duplicate detection and result reuse
- **Cost Optimization**: Intelligent API usage and caching strategies
- **Structured Output**: Consistent JSON format for all results

## Output Format

```json
{
  "event": {
    "name": "Music Festival 2025",
    "description": "Annual music festival",
    "category": "music"
  },
  "venue": {
    "name": "City Park",
    "address": "123 Main St",
    "location": {
      "city": "Amsterdam",
      "country": "Netherlands"
    }
  },
  "artists": [
    {
      "name": "Band Name",
      "genres": ["rock", "indie"],
      "country": "Netherlands",
      "socialMedia": {
        "instagram": "https://instagram.com/band",
        "spotify": "https://open.spotify.com/artist/..."
      }
    }
  ],
  "schedule": {
    "startDate": "2025-07-15",
    "timezone": "Europe/Amsterdam"
  },
  "pricing": {
    "type": "paid",
    "amount": 25.0,
    "currency": "EUR"
  }
}
```

## Project Structure

```
de_onderbuik/
├── agent/
│   ├── agents/
│   │   ├── static/          # Rule-based agents
│   │   └── dynamic/         # LLM-powered agents
│   ├── core/                # Agent framework
│   └── enrichment/          # Enrichment strategies
├── clients/                 # API clients
│   ├── image/              # Replicate integration
│   └── llm/                # OpenRouter integration
└── utils/                  # Utilities and helpers

local_pulse/                # Legacy package
├── app/                    # WhatsApp bot
├── services/               # Business logic
└── utils/                  # Utilities

tests/                      # Test suite
docs/                       # Documentation
```

## Testing

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=de_onderbuik

# Test specific module
poetry run pytest tests/unit/test_agents.py
```

## Configuration

The system uses centralized configuration via `de_onderbuik/config.yaml`:

- LLM models and parameters
- API endpoints and timeouts
- Processing thresholds
- Caching strategies

## Cost Tracking

The system includes comprehensive cost tracking for all API calls:

- OpenRouter (LLM) usage
- Replicate (computer vision) usage
- Tavily (web search) usage
- Real-time cost monitoring and reporting

## License

MIT License
