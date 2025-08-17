# Local Pulse - Simple Event Poster Analysis

A **clean**, **modular**, **PyPI-ready Python package** for extracting event information from poster images using AI.

## 🎯 Philosophy

**Simple. Functional. No Nonsense.**

- **No databases** that break and cause complexity
- **No web interfaces** that are inconsistent
- **No complex configurations** files or YAML
- **Direct parameter passing** for maximum control
- **Very verbose logging** for debugging
- **Single function call** for results

## ⚡ Quick Start

```python
from local_pulse import analyze_poster

# Basic usage
result = analyze_poster("path/to/poster.jpg")

# With custom parameters
result = analyze_poster(
    image_path="path/to/poster.jpg",
    openrouter_api_key="your-openrouter-key",
    replicate_api_key="your-replicate-key",
    confidence_threshold=0.6,
    verbose=True
)

# Check results
if result["success"]:
    print(f"Found {len(result['events'])} events")
    for event in result["events"]:
        print(f"Event: {event['eventName']}")
        print(f"Date: {event['date']}")
        print(f"Venue: {event['venue']}")
else:
    print(f"Error: {result['error']}")
```

## 🏗 Package Structure

```
local_pulse/
├── main.py                      # Batch processing script
├── images/                      # Images directory for batch processing
├── local_pulse/                 # Main package
│   ├── __init__.py             # Public API and imports
│   ├── config.py               # Configuration + master prompt template
│   ├── logger.py               # Verbose logging utilities
│   ├── poster_detection.py     # Replicate Grounding DINO integration
│   ├── multimodal_inference.py # OpenRouter multimodal analysis
│   └── utils.py                # Image processing utilities
└── tests/
    └── test_local_pulse.py     # Test suite
```

## 🛠 Installation

```bash
# Clone repository
git clone <repository-url>
cd local_pulse

# Install dependencies
poetry install

# Or with pip (minimal dependencies)
pip install opencv-python numpy aiohttp
```

## 📋 Requirements

**API Keys:**

- `OPENROUTER_API_KEY` - For multimodal analysis ([Get one here](https://openrouter.ai))
- `REPLICATE_API_KEY` - For poster detection ([Get one here](https://replicate.com))

Set API keys via:

1. **Environment variables** (recommended)
2. **`.env` file** in project root (automatically loaded)
3. **Direct parameters** to functions

**Python Dependencies:**

- `opencv-python` - Image processing
- `numpy` - Array operations
- `aiohttp` - API calls
- `python-dotenv` - .env file loading

## 🚀 Features

- **Zero Setup** - Just import and use
- **Direct Parameters** - No config files to manage
- **Verbose Logging** - Detailed progress tracking
- **Error Resilience** - Graceful failure handling
- **Functional Design** - No classes, just functions
- **Memory Safe** - Efficient image processing
- **Fast Processing** - Optimized API usage
- **Dynamic Year** - Current year automatically fetched programmatically
- **.env File Support** - Automatically loads API keys from .env file

## 📖 API Reference

### `analyze_poster(image_path, **kwargs)`

Main analysis function that processes a poster image and extracts event information.

**Parameters:**

- `image_path` (str): Path to the poster image file
- `openrouter_api_key` (str, optional): OpenRouter API key
- `replicate_api_key` (str, optional): Replicate API key
- `confidence_threshold` (float, default=0.5): Detection confidence threshold
- `max_tokens` (int, default=3000): Maximum tokens for LLM analysis
- `temperature` (float, default=0.1): LLM temperature
- `current_year` (int, optional): Current year for date validation (defaults to current year)
- `verbose` (bool, default=True): Enable verbose logging

**Returns:**

```python
{
    "success": True,
    "events": [
        {
            "eventName": "Music Festival 2025",
            "artists": ["Band A", "Band B"],
            "venue": {
                "name": "City Park",
                "address": "123 Main St"
            },
            "date": {
                "rawText": "July 15, 2025",
                "iso_8601": "2025-07-15"
            },
            "time": {
                "rawText": "7:00 PM",
                "iso_24h": "19:00"
            },
            "price": {
                "rawText": "$25",
                "amount": 25.0,
                "isFree": false
            },
            "contactInfo": {
                "website": "https://event.com",
                "email": "info@event.com"
            },
            "sponsors": ["Sponsor A"],
            "fullExtractedText": "Complete OCR text...",
            "extractionConfidence": 0.85
        }
    ],
    "total_posters_analyzed": 1,
    "successful_extractions": 1,
    "processing_time_seconds": 3.245,
    "metadata": {
        "image_path": "poster.jpg",
        "image_dimensions": [1920, 1080],
        "analysis_timestamp": "2025-01-17T16:30:00"
    }
}
```

### `analyze_poster_sync(image_path, **kwargs)`

Synchronous wrapper for `analyze_poster()`. Same parameters and return format.

### `analyze(image_path, **kwargs)`

Alias for `analyze_poster_sync()` for convenience.

## 🔧 Configuration

All configuration is done via function parameters. Default values:

```python
DEFAULT_CONFIG = {
    # API Keys (use environment variables or pass directly)
    'openrouter_api_key': os.getenv('OPENROUTER_API_KEY'),
    'replicate_api_key': os.getenv('REPLICATE_API_KEY'),

    # Analysis parameters
    'confidence_threshold': 0.5,
    'max_tokens': 3000,
    'temperature': 0.1,
    'current_year': 2025,

    # Model configuration
    'openrouter_model': 'google/gemini-2.5-flash-lite',
    'replicate_model': 'gfodor/grounding-dino',

    # Processing
    'min_poster_size': 50,
    'max_detections': 10,
    'verbose_logging': True
}
```

## 🧪 Testing

```bash
# Run tests
poetry run python test_local_pulse.py

# Test with real APIs (set environment variables first)
export OPENROUTER_API_KEY="your-key"
export REPLICATE_API_KEY="your-key"
poetry run python test_local_pulse.py
```

## 🔍 Logging

Very verbose logging is enabled by default. Logs include:

- **🚀** Analysis start/completion
- **📸** Image loading and processing
- **🤖** AI API calls and responses
- **📡** Network requests and timing
- **✅** Success confirmations
- **❌** Error details and stack traces

## 🌟 Why Simple?

The previous architecture was **complex and brittle**:

- Database systems that constantly broke
- Web interfaces with inconsistent behavior
- Complex configuration files
- Over-engineered abstractions
- Hard to debug and maintain

**Local Pulse v3.0** is **simple and reliable**:

- Single importable module
- Direct function calls
- No external dependencies except AI APIs
- Easy to understand and modify
- Functional programming principles

## 📝 Examples

### Command Line Usage

```bash
python local_pulse.py path/to/poster.jpg --verbose
```

### Integration Example

```python
import local_pulse
import os

# Set API keys
os.environ['OPENROUTER_API_KEY'] = 'your-key'
os.environ['REPLICATE_API_KEY'] = 'your-key'

# Process multiple images
image_paths = ['poster1.jpg', 'poster2.jpg', 'poster3.jpg']

for path in image_paths:
    result = local_pulse.analyze(path)

    if result['success']:
        print(f"✅ {path}: {len(result['events'])} events found")
    else:
        print(f"❌ {path}: {result['error']}")
```

### Custom Configuration

```python
import local_pulse

# High confidence, detailed analysis
result = local_pulse.analyze_poster(
    image_path="complex_poster.jpg",
    confidence_threshold=0.8,
    max_tokens=4000,
    temperature=0.05,  # More deterministic
    verbose=True
)

# Access configuration and prompts programmatically
config = local_pulse.DEFAULT_CONFIG
master_prompt = local_pulse.get_master_prompt()  # Automatically uses current year
print(f"Using model: {config['openrouter_model']}")
print(f"Current year: {config['current_year']}")  # Dynamically fetched
print(f"Master prompt length: {len(master_prompt)} characters")

# Or specify a custom year
custom_prompt = local_pulse.get_master_prompt(current_year=2030)
```

### Batch Processing

```bash
# Set environment variables
export OPENROUTER_API_KEY="your-openrouter-key"
export REPLICATE_API_KEY="your-replicate-key"

# Place images in ./images/ directory
cp your_posters/*.jpg images/

# Run batch processing
poetry run python main.py

# Results saved to batch_results.json
```

## 🔒 Error Handling

The module handles errors gracefully:

- **Image loading errors** - Invalid files, missing paths
- **API errors** - Network issues, authentication, rate limits
- **Processing errors** - Invalid responses, parsing failures
- **Configuration errors** - Missing API keys, invalid parameters

All errors return structured responses with:

```python
{
    "success": False,
    "error": "Detailed error message",
    "error_type": "ErrorClass",
    "processing_time_seconds": 0.123,
    "metadata": {...}
}
```

## 🚀 Performance

- **Fast startup** - No database initialization
- **Memory efficient** - Processes images directly
- **Concurrent API calls** - Async implementation
- **Minimal dependencies** - Only 3 core packages

## 📄 License

MIT License - Use freely in personal and commercial projects.

## 🤝 Contributing

Keep it **simple**:

1. Fork the repository
2. Make your changes
3. Test thoroughly
4. Submit a pull request

**Philosophy**: Every addition must justify its complexity. Prefer simple solutions over clever ones.

---

**Local Pulse v3.0** - Simple event poster analysis that just works. 🎯
