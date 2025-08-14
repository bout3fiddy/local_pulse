# Event Poster Processing Pipeline

An end-to-end AI system for automatically identifying, reading, and understanding event posters from user-submitted photographs with integrated cost monitoring.

## Overview

This pipeline processes event poster images through multiple stages:

**Pre-processing Stage (CPU-based)**: 0. **Image Validation & Quality Control** - Multi-stage CPU validation to filter low-quality images

**Main Processing Stage (GPU-based)**:

1. **Poster Detection & Segmentation** - YOLO model identifies and crops individual posters
2. **Perspective Correction** - OpenCV corrects skewed poster images
3. **Multi-modal Analysis** - Gemini 2.5 Flash performs OCR, QR decoding, and data extraction using modular prompt system
4. **Validation & Aggregation** - Structured validation and final event compilation

## 🏗️ Architecture

The system is built with a clean, modular architecture:

```
src/
├── pipeline.py              # Main pipeline orchestrator
├── processors/              # Specialized processing modules
│   ├── poster_detector.py   # YOLO-based detection
│   ├── image_processor.py   # Perspective correction
│   ├── multimodal_processor.py # Gemini 2.5 Flash multi-modal analysis
│   └── validation_processor.py # Data validation
├── validators/              # Image pre-processing validation
│   ├── image_validator.py   # Quality checks and filtering
│   └── hash_database.py     # Duplicate detection
├── services/                # External API clients
│   ├── replicate_client.py  # Replicate API integration
│   └── gemini_client.py     # Google Gemini integration
└── core/                    # Infrastructure components
    └── monitoring.py        # Cost monitoring system
prompts/                     # Modular LLM prompt system
├── master_prompt.txt        # Core prompt template
└── heuristics/              # Specialized reasoning heuristics
    ├── 01_disambiguate_entities.txt
    ├── 02_normalize_date_time.txt
    ├── 03_identify_sponsors.txt
    ├── 04_assess_confidence.txt
    └── 05_detect_language.txt
```

### Key Features

- **Modular Prompt System**: Dynamic LLM prompt construction with external heuristics
- **Pre-processing Validation**: CPU-based quality filtering before expensive AI processing
- **Duplicate Detection**: SHA-256 and perceptual hash-based duplicate prevention
- **Modular Design**: Each processing step is a separate, configurable module
- **Cost Monitoring**: Real-time tracking of API usage and costs
- **Async Processing**: Non-blocking pipeline execution
- **Batch Support**: Process multiple images concurrently
- **Error Resilience**: Comprehensive error handling and fallbacks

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
HUGGINGFACE_API_TOKEN=your_huggingface_token
ALERT_EMAIL=admin@example.com
GOOGLE_APPLICATION_CREDENTIALS=path/to/firestore-credentials.json
```

## Usage

### API Server

```bash
poetry run uvicorn main:app --reload
```

### Direct Usage

```python
from pipeline import EventPosterPipeline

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
from src.processors import PosterDetector, MultiModalProcessor
from src.validators import ImageValidator, HashDatabase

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

## Development

```bash
# Run tests
poetry run pytest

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
