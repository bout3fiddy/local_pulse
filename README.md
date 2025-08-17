# Local Pulse - AI Event Poster Analysis

A **simple**, **modular** Python package for extracting event information from poster images using AI.

## 🎯 Philosophy

**Simple. Functional. No Nonsense.**

- No databases or complex configurations
- Direct parameter passing for maximum control
- Verbose logging for debugging
- Single function call for results

## ⚡ Quick Start

### Install

```bash
git clone <repository-url>
cd local_pulse
poetry install
```

### Set API Keys

```bash
export OPENROUTER_API_KEY="your-openrouter-key"  # For multimodal analysis
export REPLICATE_API_KEY="your-replicate-key"    # For poster detection
```

### Python API

```python
import local_pulse

# Basic usage
result = local_pulse.analyze_poster("path/to/poster.jpg")

if result["success"]:
    for event in result["events"]:
        print(f"Event: {event['eventName']}")
        print(f"Venue: {event['venue']['name']}")
        print(f"Date: {event['date']['rawText']}")
```

### Command Line Scripts

```bash
# 🎯 Complete Pipeline (detect + analyze + save)
python e2e_pipeline.py "./images/poster.jpg"
python e2e_pipeline.py "./images/"

# 🔍 Poster Segmentation Only (saves cropped posters)
python identify_posters.py "https://example.com/poster.jpg"
python identify_posters.py "./images/poster.jpg" --output ./segments

# 🧠 Multimodal Inference Only (prints JSON to console)
python infer.py "https://example.com/poster.jpg" --pretty
python infer.py "./images/" --model "anthropic/claude-3.5-sonnet"
```

## 🚀 Features

- **Zero Setup** - Just import and use
- **Smart Input Detection** - Auto-detects URLs, files, directories
- **Multiple Workflows** - Segmentation, inference, or complete pipeline
- **Error Resilience** - Graceful failure handling
- **Memory Safe** - Efficient image processing
- **Verbose Logging** - Detailed progress tracking

## 📋 Requirements

**API Keys:**

- `OPENROUTER_API_KEY` - [Get one here](https://openrouter.ai)
- `REPLICATE_API_KEY` - [Get one here](https://replicate.com)

**Dependencies:**

- `opencv-python` - Image processing
- `numpy` - Array operations
- `aiohttp` - API calls
- `python-dotenv` - Environment variables

## 📖 Scripts Overview

### `e2e_pipeline.py` - Complete Pipeline

**Purpose:** Full poster analysis workflow  
**Input:** Local files/directories  
**Output:** JSON files + batch summaries

```bash
python e2e_pipeline.py "./images/poster.jpg"
```

### `identify_posters.py` - Poster Segmentation

**Purpose:** Extract individual posters from images  
**Input:** URLs, files, directories, URL lists  
**Output:** Segmented poster images in `./segmented_posters/`

```bash
python identify_posters.py "https://example.com/poster.jpg"
python identify_posters.py "./images/" --confidence 0.6
```

### `infer.py` - Multimodal Analysis

**Purpose:** Extract event data from images  
**Input:** URLs, files, directories, URL lists  
**Output:** JSON data printed to console

```bash
python infer.py "./images/poster.jpg" --pretty
python infer.py "urls.txt" --model "gpt-4-vision-preview"
```

## 📄 Output Format

**Event Data Structure:**

```json
{
  "eventName": "Music Festival 2025",
  "artists": ["Band A", "Band B"],
  "venue": { "name": "City Park", "address": "123 Main St" },
  "date": { "rawText": "July 15, 2025", "iso_8601": "2025-07-15" },
  "time": { "rawText": "7:00 PM", "iso_24h": "19:00" },
  "price": { "rawText": "$25", "amount": 25.0, "isFree": false },
  "extractionConfidence": 0.85
}
```

## 🧪 Testing

```bash
# Test with example image
python e2e_pipeline.py example/example_image.JPG

# Run test suite
poetry run pytest tests/ -v
```

## 🔧 Configuration

Default settings can be customized via function parameters:

```python
result = local_pulse.analyze_poster(
    image_path="poster.jpg",
    confidence_threshold=0.6,    # Detection confidence
    max_tokens=4000,             # LLM max tokens
    temperature=0.1,             # LLM creativity
    openrouter_model="google/gemini-2.0-flash-exp"
)
```

## 📁 Project Structure

```
local_pulse/
├── e2e_pipeline.py              # Complete pipeline script
├── identify_posters.py          # Poster segmentation script
├── infer.py                     # Multimodal inference script
├── local_pulse/                 # Core package
│   ├── __init__.py             # Public API
│   ├── poster_detection.py     # Replicate integration
│   ├── multimodal_inference.py # OpenRouter integration
│   ├── config.py               # Configuration
│   └── utils.py                # Utilities
├── example/                     # Sample data
└── tests/                       # Test suite
```

## 🔒 Error Handling

All functions return structured responses:

```python
{
    "success": True/False,
    "events": [...],           # Extracted events (if success)
    "error": "Error message",  # Error details (if failed)
    "processing_time_seconds": 3.245
}
```

## 📄 License

MIT License - Use freely in personal and commercial projects.

---

**Local Pulse v3.0** - Simple event poster analysis that just works. 🎯
