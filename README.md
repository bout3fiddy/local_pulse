# Event Poster Processing Pipeline

An end-to-end AI system for automatically identifying, reading, and understanding event posters from user-submitted photographs with provider-agnostic AI architecture and integrated cost monitoring.

## Overview

This pipeline processes event poster images through multiple stages:

**Pre-processing Stage (CPU-based)**: 0. **Image Validation & Quality Control** - Multi-stage CPU validation to filter low-quality images

**Main Processing Stage**:

1. **Poster Detection & Segmentation** - AI-powered object detection identifies and crops individual posters
2. **Perspective Correction** - OpenCV corrects skewed poster images
3. **Multi-modal Analysis** - AI-powered OCR, QR decoding, and data extraction using modular prompt system
4. **Validation & Aggregation** - Structured validation and final event compilation

**AI Provider Independence**: All AI operations go through abstracted interfaces, enabling seamless switching between providers (OpenAI, Google, Anthropic, etc.) via Portkey.

## 🏗️ Architecture

The system is built with a clean, modular architecture:

```
app/                         # Main application directory
├── main.py                  # FastAPI application entry point
├── pipeline.py              # Main pipeline orchestrator
├── api/                     # API endpoints
│   └── v1/                  # API version 1
│       └── monitoring.py    # Monitoring endpoints
├── core/                    # Core infrastructure
│   ├── config.py            # Configuration management
│   ├── monitoring.py        # Cost monitoring system
│   └── prompt_manager.py    # Advanced prompt system v3.0
├── models/                  # Data models
│   └── models.py            # Pydantic models
├── processors/              # Specialized processing modules
│   ├── poster_detector.py   # AI-powered object detection
│   ├── image_processor.py   # Perspective correction
│   ├── multimodal_processor.py # AI-powered multi-modal analysis
│   └── validation_processor.py # Data validation
├── providers/               # AI provider implementations
│   └── portkey_provider.py  # Portkey unified AI gateway
├── services/                # External service integrations (legacy)
├── utils/                   # Utility functions
│   └── utils.py             # Helper functions
└── validators/              # Image pre-processing validation
    ├── image_validator.py   # Quality checks and filtering
    └── hash_database.py     # Duplicate detection
prompts/                     # Advanced Modular LLM Prompt System v3.0
├── master_prompt.txt        # Core prompt template
└── heuristics/              # Specialized reasoning heuristics (9 modules)
    ├── 01_disambiguate_entities.txt
    ├── 02_normalize_date_time.txt
    ├── 03_handle_date_ranges.txt
    ├── 04_extract_pricing_tickets.txt
    ├── 05_extract_contact_info.txt
    ├── 06_categorize_event.txt
    ├── 07_identify_sponsors.txt
    ├── 08_assess_confidence.txt
    └── 09_detect_language.txt
tests/                       # Test suite
├── unit/                    # Unit tests
├── integration/             # Integration tests
└── fixtures/                # Test fixtures
docs/                        # Documentation
static/                      # Static assets (HTML files)
```

### Key Features

- **🔄 AI Provider Independence**: Complete abstraction from specific AI providers via Portkey unified gateway
- **🚀 Advanced Modular Prompt System v3.0**: Production-grade LLM prompt system with 25+ field comprehensive schema and 9 specialized heuristic modules
- **⚡ Pre-processing Validation**: CPU-based quality filtering before expensive AI processing
- **🔍 Duplicate Detection**: SHA-256 and perceptual hash-based duplicate prevention
- **🧩 Modular Design**: Each processing step is a separate, configurable module
- **💰 Cost Monitoring**: Real-time tracking of AI usage and costs across all providers
- **⚡ Async Processing**: Non-blocking pipeline execution
- **📦 Batch Support**: Process multiple images concurrently
- **🛡️ Error Resilience**: Comprehensive error handling and fallbacks
- **🔐 Secure Configuration**: Environment-based secrets management with Google Cloud integration

## Installation

```bash
# Install dependencies
poetry install

# Activate the virtual environment
poetry shell
```

## Environment Variables

Create a `.env` file with:

```env
GOOGLE_API_KEY=your_gemini_api_key
REPLICATE_API_TOKEN=your_replicate_token
ALERT_EMAIL=admin@example.com
GOOGLE_APPLICATION_CREDENTIALS=path/to/firestore-credentials.json
```

## Usage

### API Server

```bash
poetry run uvicorn app.main:app --reload
```

### Direct Usage

```python
from app.pipeline import EventPosterPipeline

# Basic usage
pipeline = EventPosterPipeline()
result = await pipeline.process_image("path/to/image.jpg")
print(result)

# Advanced configuration
pipeline = EventPosterPipeline(
    poster_detector_config={"confidence_threshold": 0.7},
    image_processor_config={"blur_kernel_size": 5},
    multimodal_processor_config={"current_year": 2025}
)

# Batch processing
results = await pipeline.process_batch(["img1.jpg", "img2.jpg"])

# Configure pre-processing validation
pipeline = EventPosterPipeline(
    enable_preprocessing=True,
    image_validator_config={
        "BLUR_THRESHOLD": 120.0,
        "CONTRAST_THRESHOLD": 60,
        "MIN_CONTOUR_COUNT": 75
    }
)

# Disable pre-processing (for testing)
pipeline = EventPosterPipeline(enable_preprocessing=False)
```

### Modular Usage

```python
from app.processors import PosterDetector, MultiModalProcessor
from app.validators import ImageValidator, HashDatabase

# Use individual processors
detector = PosterDetector(confidence_threshold=0.8)
posters = await detector.detect_posters("image.jpg")

multimodal = MultiModalProcessor()
event_data = await multimodal.analyze_poster(posters[0])

# Use image validator independently
hash_db = HashDatabase()
validator = ImageValidator(hash_database=hash_db)
result = validator.validate_image("test_image.jpg")

if result["is_valid"]:
    print("✅ Image passed validation")
else:
    print(f"❌ Validation failed: {result['reason']}")
```

### Monitoring Dashboard

Open `monitoring_dashboard.html` in your browser to access the cost monitoring dashboard.

## API Endpoints

- `POST /process-image` - Process a single image
- `POST /process-batch` - Process multiple images
- `GET /health` - Health check
- `GET /pipeline-info` - Pipeline configuration info
- `GET /monitoring/status` - Cost monitoring status
- `GET /monitoring/logs` - API usage logs
- `POST /monitoring/budget` - Update budget settings

## Comprehensive Event Data Schema

The v3.0 system extracts detailed event information with 25+ fields:

- **Basic Info**: Event name, categories, artists
- **Venue**: Name and address
- **Date/Time**: Start/end dates, recurrence patterns, time information
- **Pricing**: Amount, currency, free events, ticketing platforms
- **Contact**: Website, email, social media handles
- **Content**: Full text extraction, language detection, QR codes
- **Quality**: Extraction confidence scoring

## Development

```bash
# Run tests
poetry run pytest

# Test prompt system v3.0
poetry run python tests/integration/test_prompt_v3.py

# Format code
poetry run black src/

# Type checking
poetry run mypy src/

# Lint code
poetry run flake8 src/
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md) - Detailed system architecture
- [Preprocessing Pipeline](docs/PREPROCESSING_PIPELINE.md) - Image validation details
- [Hybrid Pipeline](docs/HYBRID_PIPELINE_IMPLEMENTATION.md) - Multi-modal processing
- [Changelog](docs/CHANGELOG.md) - Version history

## License

MIT License - see LICENSE file for details.
