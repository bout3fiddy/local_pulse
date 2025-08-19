# Local Pulse - AI Event Poster Analysis

A **simple**, **modular** Python package for extracting event information from poster images using AI. Now with **WhatsApp Bot integration** for easy mobile access!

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

### Complete Setup Guide

For detailed setup instructions for all required services:  
**📖 [Manual Setup Guide](docs/manual_setup.md)**

This covers Google Cloud Platform, OpenRouter, Replicate, Twilio WhatsApp, and ngrok configuration.

### Quick API Keys Setup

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

### Local Development

```bash
# 🏠 Complete local development environment
./dev_local.sh
```

The local development script automatically:

- ✅ Validates prerequisites and environment variables
- ✅ Installs dependencies with Poetry
- ✅ Starts FastAPI server with hot reload
- ✅ Launches ngrok tunnel for webhook testing
- ✅ Provides webhook URLs for Twilio configuration
- ✅ Uses production-matching domain for consistency

### Production WhatsApp Deployment

```bash
# One-command deployment (30 seconds - 2 minutes)
./deploy.sh --setup-env

# Quick redeployment for development
./quick_deploy.sh
```

**Benefits:**

- ✅ **Fast deployment** (30 seconds - 2 minutes)
- ✅ **Git-based workflow** with instant rollbacks
- ✅ **Predictable pricing**
- ✅ **Zero Docker complexity** - Platform handles everything

**Deployment Guide:**

- 📖 [Production Deployment Guide](docs/deployment.md) - Complete setup instructions

### Command Line Scripts

```bash
# 🎯 Complete Pipeline (detect + analyze + save)
poetry run python e2e_pipeline.py "./images/poster.jpg"
poetry run python e2e_pipeline.py "./images/"

# 🔍 Poster Segmentation Only (saves cropped posters)
poetry run python scripts/identify_posters.py "https://example.com/poster.jpg"
poetry run python scripts/identify_posters.py "./images/poster.jpg" --output ./segments

# 🧠 Multimodal Inference Only (prints JSON to console)
poetry run python scripts/infer.py "https://example.com/poster.jpg" --pretty
poetry run python scripts/infer.py "./images/" --model "anthropic/claude-3.5-sonnet"
```

## 🚀 Features

- **Zero Setup** - Just import and use
- **Smart Input Detection** - Auto-detects URLs, files, directories
- **Advanced CPU-based Refinement** - Tightens bounding boxes for better poster detection
- **Multiple Workflows** - Segmentation, inference, or complete pipeline
- **Error Resilience** - Graceful failure handling
- **Memory Safe** - Efficient image processing
- **Modular Architecture** - Clean separation of services and utilities
- **Verbose Logging** - Detailed progress tracking

## 📋 Requirements

**API Keys:**

- `OPENROUTER_API_KEY` - [Get one here](https://openrouter.ai)
- `REPLICATE_API_KEY` - [Get one here](https://replicate.com)

**Dependencies:**

- `opencv-python` - Image processing
- `numpy` - Array operations
- `scikit-learn` - CPU-based refinement algorithms
- `aiohttp` - API calls
- `python-dotenv` - Environment variables
- `replicate` - Grounding DINO API client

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
    confidence_threshold=0.6,         # Detection confidence
    max_tokens=4000,                  # LLM max tokens
    temperature=0.1,                  # LLM creativity
    openrouter_model="google/gemini-2.5-flash-lite",
    enable_bbox_refinement=True,      # Enable CPU refinement
    refinement_method="auto",         # auto/edges/morphology/color/combined
    aspect_ratio_filter=True,         # Filter by poster aspect ratios
    target_aspect_ratio=1.4,          # Expected height/width ratio
    refinement_padding=20             # Padding for refinement analysis
)
```

### 🎯 CPU-Based Refinement

The system now includes advanced CPU-based post-processing to refine bounding boxes detected by Grounding DINO:

- **Edge Detection**: Uses Canny edge detection to find precise poster boundaries
- **Morphological Operations**: Applies opening/closing to clean up detection noise
- **Color Clustering**: Uses K-means to separate poster from background
- **Aspect Ratio Filtering**: Filters detections by expected poster proportions
- **Automatic Method Selection**: Tries multiple methods and picks the best result

This dramatically improves detection accuracy, especially for posters with loose initial bounding boxes.

## 📁 Project Structure

```
local_pulse/
├── 🚀 Core Scripts
│   ├── dev_local.sh             # Local development environment
│   ├── deploy.sh                # Production deployment
│   ├── quick_deploy.sh          # Quick redeployment
│   └── e2e_pipeline.py          # Complete pipeline script
│
├── 🛠️ Helper Scripts
│   └── scripts/
│       ├── identify_posters.py  # Poster segmentation script
│       └── infer.py             # Multimodal inference script
│
├── 🐍 Python Package
│   ├── local_pulse/             # Core package
│   │   ├── __init__.py         # Public API
│   │   ├── config.py           # Configuration
│   │   ├── logger.py           # Logging utilities
│   │   ├── prompt.py           # LLM prompts
│   │   ├── app/                # WhatsApp bot application
│   │   ├── services/           # Business logic services
│   │   └── utils/              # Specialized utilities
│   └── tests/                  # Comprehensive test suite
│
├── 📚 Documentation & Config
│   ├── README.md               # Main documentation
│   ├── docs/                   # Detailed guides
│   ├── pyproject.toml          # Poetry dependencies
│   ├── Dockerfile              # Container configuration
│   └── railway.toml            # Platform configuration
│
└── 📦 Data Directories (git-ignored)
    ├── example/                # Sample data
    ├── images/                 # Test images
    ├── parsed_events/          # Output data
    └── segmented_posters/      # Detected posters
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

**Local Pulse v3.0** - Advanced event poster analysis with CPU-based refinement. 🎯

### 🆕 What's New in v3.0

- **🖼️ Advanced Bounding Box Refinement**: CPU-based post-processing dramatically improves detection accuracy
- **🏗️ Modular Architecture**: Clean separation of services and utilities for better maintainability
- **🔧 Comprehensive Configuration**: Fine-tune every aspect of the detection and refinement pipeline
- **✅ Extensive Testing**: Full test coverage including refinement algorithms and edge cases
- **📈 Better Performance**: Optimized image processing and more accurate poster extraction
