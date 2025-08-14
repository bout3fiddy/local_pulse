# AI Event Poster Processing Pipeline

An end-to-end AI system for automatically identifying, reading, and understanding event posters from user-submitted photographs.

## Overview

This pipeline processes event poster images through four main steps:

1. **Poster Detection & Segmentation** - YOLO model identifies and crops individual posters
2. **Perspective Correction** - OpenCV corrects skewed poster images
3. **Text Recognition (OCR)** - TrOCR extracts text from corrected images
4. **Language Identification & Data Extraction** - Identifies language and extracts structured event data

## Architecture

- **Poster Detection**: YOLO v9/v10 model hosted on Replicate/Hugging Face
- **Perspective Correction**: OpenCV running on main backend
- **OCR**: TrOCR model hosted on Replicate/Hugging Face
- **Data Extraction**: Google Gemini 2.5 Flash API + langdetect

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

pipeline = EventPosterPipeline()
result = await pipeline.process_image("path/to/image.jpg")
print(result)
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
