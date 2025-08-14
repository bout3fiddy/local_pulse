# AI Event Poster Processing Pipeline

An end-to-end AI system for automatically identifying, reading, and understanding event posters from user-submitted photographs with integrated cost monitoring.

## Overview

This pipeline processes event poster images through multiple stages:

**Pre-processing Stage (CPU-based)**: 0. **Image Validation & Quality Control** - Multi-stage CPU validation to filter low-quality images

**Main Processing Stage (GPU-based)**:

1. **Poster Detection & Segmentation** - YOLO model identifies and crops individual posters
2. **Perspective Correction** - OpenCV corrects skewed poster images
3. **Multi-modal Analysis** - Gemini 1.5 Pro performs OCR, QR decoding, and data extraction
4. **Validation & Aggregation** - Structured validation and final event compilation

## 🏗️ Modular Architecture

The system is built with a clean, modular architecture:

```
src/
├── pipeline.py              # Main pipeline orchestrator
├── processors/              # Specialized processing modules
│   ├── poster_detector.py   # YOLO-based detection
│   ├── image_processor.py   # Perspective correction
│   ├── ocr_processor.py     # TrOCR text extraction
│   └── event_data_extractor.py # Gemini data extraction
├── services/                # External API clients
│   ├── replicate_client.py  # Replicate API integration
│   └── gemini_client.py     # Google Gemini integration
└── core/                    # Infrastructure components
    └── monitoring.py        # Cost monitoring system
```

### Key Features

- **Pre-processing Validation**: CPU-based quality filtering before expensive AI processing
- **Duplicate Detection**: SHA-256 and perceptual hash-based duplicate prevention
- **Modular Design**: Each processing step is a separate, configurable module
- **Cost Monitoring**: Real-time tracking of API usage and costs
- **Async Processing**: Non-blocking pipeline execution
- **Batch Support**: Process multiple images concurrently
- **Error Resilience**: Comprehensive error handling and fallbacks

## Installation

```bash
pip install -r requirements.txt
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
uvicorn main:app --reload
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
    ocr_processor_config={"enhance_before_ocr": True},
    event_extractor_config={"confidence_threshold": 0.8}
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
from src.processors import PosterDetector, OCRProcessor
from src.validators import ImageValidator, HashDatabase

# Use individual processors
detector = PosterDetector(confidence_threshold=0.8)
posters = await detector.detect_posters("image.jpg")

ocr = OCRProcessor(enhance_before_ocr=True)
text = await ocr.extract_text(posters[0])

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

### Web Interface

Open `web_interface.html` in your browser to test the API endpoints.

## API Endpoints

### Core Processing

- `POST /process-image` - Process a single image
- `POST /process-batch` - Process multiple images
- `GET /health` - Health check

### Cost Monitoring

- `GET /monitoring/status` - Get current monitoring status
- `GET /monitoring/budget` - Get budget configuration
- `PUT /monitoring/budget` - Update budget configuration
- `GET /monitoring/costs/{hours}` - Get cost summary for time period
- `GET /monitoring/pricing` - Get current API pricing
- `POST /monitoring/refresh-pricing` - Refresh pricing data
- `POST /monitoring/test-alert` - Test alert functionality

## Output Format

```json
{
  "events": [
    {
      "title": "Event Title",
      "artists": ["Artist 1", "Artist 2"],
      "venue": "Venue Name",
      "date": "2024-01-15",
      "time": "20:00",
      "language": "en",
      "confidence": 0.95
    }
  ]
}
```
