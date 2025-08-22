# AI Technology Stack

This document provides an accurate technical overview of Local Pulse's AI components, based on the actual implementation in the codebase.

## AI Pipeline Overview

Local Pulse uses a two-stage AI pipeline:

1. **Poster Detection**: Grounding DINO via Replicate API to identify poster regions
2. **Event Extraction**: Multimodal LLM via OpenRouter API to extract structured event data

```mermaid
graph TB
    A[Input Image] --> B[Base64 Encoding]
    B --> C[Grounding DINO Detection]
    C --> D[Poster Crop Extraction]
    D --> E[LLM Analysis]
    E --> F[JSON Parsing & Validation]
    F --> G[Confidence Scoring]
    G --> H[Structured Output]
```

## Stage 1: Poster Detection (Grounding DINO)

### Implementation Details

**Service**: `local_pulse/services/poster_detection.py`  
**Model**: `adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa`  
**API**: Replicate SDK

### Configuration

From `local_pulse/config.py`:

```python
DINO_CONFIG = {
    'prompt': 'page',                    # Query text for DINO model
    'box_threshold': 0.4,               # Confidence threshold for bounding box detection
    'text_threshold': 0.2,              # Text detection threshold
    'show_visualisation': False,        # Whether to return visualization image
}

ANALYSIS_CONFIG = {
    'confidence_threshold': 0.5,
    'min_poster_size': 50,
    'max_detections': 10,
}
```

### API Call Implementation

```python
async def detect_posters_replicate(image_base64: str, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Detect posters using Replicate Grounding DINO API with official SDK."""

    client = replicate.Client(api_token=config.get('replicate_api_key'))

    input_data = {
        "image": f"data:image/png;base64,{image_base64}",
        "query": config.get('prompt', 'page'),
        "box_threshold": config.get('box_threshold', 0.4),
        "text_threshold": config.get('text_threshold', 0.2),
        "show_visualisation": config.get('show_visualisation', False)
    }

    model_version = config.get('replicate_model', 'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa')
    output = client.run(model_version, input=input_data)

    # Extract detections from output
    if isinstance(output, dict):
        detections = output.get('detections', [])
    elif isinstance(output, list):
        detections = output
    else:
        detections = []

    return detections
```

### Detection Processing

The system processes detections with validation and filtering:

```python
def extract_poster_crops(image: np.ndarray, detections: List[Dict[str, Any]],
                        config: Dict[str, Any]) -> List[np.ndarray]:
    """Extract cropped poster images from detection results."""

    poster_images = []
    min_size = config.get('min_poster_size', 50)
    box_threshold = config.get('box_threshold', 0.4)

    for detection in detections:
        bbox = detection.get('bbox', [])
        confidence = detection.get('confidence', 0.0)

        # Validate detection
        if len(bbox) != 4 or confidence < box_threshold:
            continue

        # Extract coordinates (pixel coordinates from DINO)
        x1, y1, x2, y2 = [int(coord) for coord in bbox]

        # Validate size and bounds
        h, w = image.shape[:2]
        x1, y1 = max(0, min(x1, w)), max(0, min(y1, h))
        x2, y2 = max(0, min(x2, w)), max(0, min(y2, h))

        crop_width, crop_height = x2 - x1, y2 - y1

        if crop_width >= min_size and crop_height >= min_size:
            crop = image[y1:y2, x1:x2]
            poster_images.append(crop)

    # Fallback to full image if no posters detected
    if not poster_images and config.get('graceful_fallback', True):
        poster_images = [image]

    return poster_images
```

## Stage 2: Multimodal LLM Analysis

### Implementation Details

**Service**: `local_pulse/services/llm_interpret_poster_and_create_json.py`  
**Default Model**: `google/gemini-2.5-flash-lite`  
**API**: OpenRouter

### Configuration

From `local_pulse/config.py`:

```python
API_CONFIG = {
    'openrouter_api_key': os.getenv('OPENROUTER_API_KEY'),
    'openrouter_base_url': 'https://openrouter.ai/api/v1/chat/completions',
    'openrouter_model': 'google/gemini-2.5-flash-lite',
    'openrouter_site_url': 'https://local-pulse.ai',
    'openrouter_site_name': 'Local Pulse',
}

ANALYSIS_CONFIG = {
    'max_tokens': 3000,
    'temperature': 0.1,
}
```

### Prompt Template

The actual prompt template from `local_pulse/prompt.py`:

```python
MASTER_PROMPT_TEMPLATE = """
Current year: {current_year}.

Analyze this event poster image and extract structured event information.
Extract all visible text, dates, locations, prices, and event details.
An image may contain multiple posters; process each event separately.

Return ONLY valid JSON with this exact schema:

{{
  "eventName": "string or null",
  "artists": ["string"],
  "venue": {{
    "name": "string or null",
    "address": "string or null",
    "locationDetails": "string or null"
  }},
  "date": {{
    "rawText": "string or null",
    "startDate_iso_8601": "YYYY-MM-DD or null",
    "endDate_iso_8601": "YYYY-MM-DD or null"
  }},
  "time": {{
    "rawText": "string or null",
    "startTime_24h": "HH:MM or null",
    "endTime_24h": "HH:MM or null"
  }},
  "price": {{
    "rawText": "string or null",
    "priceDescription": "string or null",
    "priceRange": ["float or null", "float or null"],
    "currency": "string (ISO 4217) or null",
    "isFree": "boolean"
  }},
  "contactInfo": {{
    "website": "string or null",
    "email": "string or null",
    "phone": "string or null",
    "socialMedia": [
      {{
        "platform": "string or null",
        "handle": "string or null"
      }}
    ]
  }},
  "sponsors": ["string"],
  "qrCodeURL": "string or null",
  "fullExtractedText": "string",
  "detectedLanguage": "string (ISO 639-1) or null",
  "extractionConfidence": "float (0.0 to 1.0)"
}}

Important Rules:
1. Do not deviate from the schema. Use null for any missing information.
2. Focus on accuracy. Extract exactly what you see, but interpret it according to these rules.
3. Infer the Year: Use the {current_year} to resolve dates where the year is not specified. If a date (e.g., "May 10") has already passed in the current year, assume it refers to the next year.
4. Handle Ranges:
    a. For date ranges (e.g., "30 & 31 August"), populate both startDate_iso_8601 and endDate_iso_8601. If it's a single-day event, set both fields to the same date.
    b. For time ranges (e.g., "20:00 - 01:00"), populate startTime_24h and endTime_24h.
    c. For price ranges (e.g., "17-22 euro"), populate the priceRange array (e.g., [17.0, 22.0]).
5. Clean the Data: Remove decorative characters (e.g., '+++', '---', '*') from extracted data like artist names.
6. Differentiate Locations: Use venue.address for formal street addresses. Use venue.locationDetails for descriptive text (e.g., "Behind the palmtree"). Do not put prices or other non-location text in either field.
7. Describe Complex Prices: For conditional pricing (e.g., "Free if you wear a tie, otherwise €2"), set priceDescription to the full rule. Set isFree to true only if entry is unconditionally free.
8. Extract Currency: Identify currency symbols (€, $) or names (euro) and convert them to their three-letter ISO 4217 code (e.g., 'EUR', 'USD'). If no currency is specified, set the field to null.
9. Handle Social Media / URL: Look for social media icons (e.g., Instagram, Facebook) or text. Extract the platform and handle into the socialMedia array. Do not put social media handles in the website field.
"""
```

### LLM API Integration

#### OpenRouter Integration

```python
class OpenRouterMultiModalAnalyzer:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.logger = get_logger()

        if not config.get('openrouter_api_key'):
            raise MultimodalInferenceError("OpenRouter API key is required")

    async def analyze(self, image_base64: str) -> Optional[str]:
        """Analyze poster using OpenRouter multimodal API."""

        prompt = load_master_prompt(self.config.get('current_year', 2025))

        headers = {
            "Authorization": f"Bearer {self.config['openrouter_api_key']}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.config.get('openrouter_site_url', 'https://local-pulse.ai'),
            "X-Title": self.config.get('openrouter_site_name', 'Local Pulse')
        }

        payload = {
            "model": self.config.get('openrouter_model', 'google/gemini-2.5-flash-lite'),
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_base64}"}
                        }
                    ]
                }
            ],
            "max_tokens": self.config.get('max_tokens', 3000),
            "temperature": self.config.get('temperature', 0.1)
        }

        async with aiohttp.ClientSession() as session:
            url = self.config.get('openrouter_base_url', 'https://openrouter.ai/api/v1/chat/completions')
            async with session.post(url, headers=headers, json=payload) as response:
                if response.status == 200:
                    result = await response.json()
                    choices = result.get('choices', [])
                    if choices:
                        return choices[0].get('message', {}).get('content', '')
                else:
                    error_text = await response.text()
                    raise MultimodalInferenceError(f"OpenRouter API error ({response.status}): {error_text}")

        return None
```

## Stage 3: Response Processing

### JSON Extraction

The actual implementation for parsing LLM responses:

```python
def parse_and_validate_response(content: str) -> Optional[Dict[str, Any]]:
    """Parse and validate OpenRouter response content."""

    try:
        # Find JSON content in response
        json_start = content.find('{')
        json_end = content.rfind('}') + 1

        if json_start == -1 or json_end == 0:
            return None

        json_str = content[json_start:json_end]
        event_data = json.loads(json_str)

        # Validate the structure
        if not validate_event_data_structure(event_data):
            return None

        # Enhance and normalize the data
        enhanced_data = enhance_event_data(event_data)
        return enhanced_data

    except json.JSONDecodeError:
        return None
    except Exception:
        return None
```

### Data Validation

Actual validation implementation:

```python
def validate_event_data_structure(data: Dict[str, Any]) -> bool:
    """Validate that the extracted data has the expected structure."""

    # Check required top-level fields
    required_fields = ['eventName', 'artists', 'venue', 'date', 'time', 'fullExtractedText']

    for field in required_fields:
        if field not in data:
            return False

    # Check venue structure
    venue = data.get('venue', {})
    if not isinstance(venue, dict) or 'name' not in venue:
        return False

    # Check date structure
    date_info = data.get('date', {})
    if not isinstance(date_info, dict) or 'rawText' not in date_info:
        return False

    # Check time structure - can be null or a dict
    time_info = data.get('time', {})
    if time_info is not None and not isinstance(time_info, dict):
        return False
    if isinstance(time_info, dict) and 'rawText' not in time_info:
        return False

    # Check arrays
    if not isinstance(data.get('artists', []), list):
        return False

    if 'sponsors' in data and not isinstance(data.get('sponsors'), list):
        return False

    return True
```

### Confidence Scoring

Actual confidence calculation from the code:

```python
def calculate_confidence_score(data: Dict[str, Any]) -> float:
    """Calculate confidence score based on data completeness and quality."""

    try:
        score = 0.0

        # Event name (25%)
        if data.get('eventName'):
            score += 0.25

        # Artists (20%)
        if data.get('artists') and len(data['artists']) > 0:
            score += 0.20

        # Venue name (15%)
        if data.get('venue', {}).get('name'):
            score += 0.15

        # Date (20%)
        date_info = data.get('date')
        if date_info and isinstance(date_info, dict):
            if date_info.get('iso_8601'):
                score += 0.20
            elif date_info.get('rawText'):
                score += 0.10

        # Time (10%) - can be null
        time_info = data.get('time')
        if time_info and isinstance(time_info, dict):
            if time_info.get('iso_24h'):
                score += 0.10
            elif time_info.get('rawText'):
                score += 0.05

        # Full text extraction (10%)
        if data.get('fullExtractedText') and len(data['fullExtractedText']) > 20:
            score += 0.10

        return min(score, 1.0)

    except Exception:
        return 0.5
```

## Configuration System

### Default Configuration

From `local_pulse/config.py`:

```python
# API Configuration
API_CONFIG = {
    'openrouter_api_key': os.getenv('OPENROUTER_API_KEY'),
    'replicate_api_key': os.getenv('REPLICATE_API_KEY'),
    'openrouter_base_url': 'https://openrouter.ai/api/v1/chat/completions',
    'openrouter_model': 'google/gemini-2.5-flash-lite',
    'openrouter_site_url': 'https://local-pulse.ai',
    'openrouter_site_name': 'Local Pulse',
    'replicate_model': 'adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa',
}

# Analysis Parameters
ANALYSIS_CONFIG = {
    'confidence_threshold': 0.5,
    'max_tokens': 3000,
    'temperature': 0.1,
    'current_year': None,  # Set dynamically
    'min_poster_size': 50,
    'max_detections': 10,
}

# DINO Model Configuration
DINO_CONFIG = {
    'prompt': 'page',
    'box_threshold': 0.4,
    'text_threshold': 0.2,
    'show_visualisation': False,
}

# Error Handling Configuration
ERROR_CONFIG = {
    'max_retries': 3,
    'retry_delay_seconds': 1,
    'graceful_fallback': True,
    'detailed_error_messages': True,
}
```

### Configuration Usage

```python
def get_config(**overrides) -> Dict[str, Any]:
    """Get configuration with optional overrides."""
    config = DEFAULT_CONFIG.copy()

    # Set current_year dynamically if not provided
    if config['current_year'] is None and 'current_year' not in overrides:
        from datetime import datetime
        config['current_year'] = datetime.now().year

    # Only update with non-None values
    for key, value in overrides.items():
        if value is not None:
            config[key] = value

    return config
```

## Main API Function

The core `analyze_poster` function from `local_pulse/__init__.py`:

```python
async def analyze_poster(
    image_path: str,
    openrouter_api_key: Optional[str] = None,
    replicate_api_key: Optional[str] = None,
    confidence_threshold: float = 0.5,
    max_tokens: int = 3000,
    temperature: float = 0.1,
    current_year: Optional[int] = None,
    verbose: bool = True,
    **kwargs
) -> Dict[str, Any]:
    """
    Analyze an event poster image and extract structured event information.

    Returns:
        Dictionary with 'success', 'events', 'error', 'processing_time_seconds', 'metadata'
    """

    # Build configuration
    config = get_config(
        openrouter_api_key=openrouter_api_key,
        replicate_api_key=replicate_api_key,
        confidence_threshold=confidence_threshold,
        max_tokens=max_tokens,
        temperature=temperature,
        current_year=current_year,
        verbose_logging=verbose,
        **kwargs
    )

    try:
        # Validate API keys
        validate_api_keys(config)

        # Load and validate image
        image = load_image(image_path)

        # Detect and extract posters
        poster_crops = await detect_and_extract_posters(image, config)

        # Analyze each poster crop
        all_events = []
        for poster_crop in poster_crops:
            event_data = await analyze_poster_complete(poster_crop, config)
            if event_data:
                all_events.append(event_data)

        # Return results
        return {
            "success": True,
            "events": all_events,
            "total_posters_analyzed": len(poster_crops),
            "successful_extractions": len(all_events),
            "processing_time_seconds": total_time,
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat(),
                "package_version": __version__,
                "configuration": {
                    "confidence_threshold": config['confidence_threshold'],
                    "max_tokens": config['max_tokens'],
                    "temperature": config['temperature'],
                    "openrouter_model": config.get('openrouter_model'),
                    "replicate_model": config.get('replicate_model')
                }
            }
        }

    except Exception as e:
        return {
            "success": False,
            "events": [],
            "error": str(e),
            "error_type": type(e).__name__,
            "processing_time_seconds": total_time,
            "metadata": {
                "image_path": image_path,
                "analysis_timestamp": datetime.now().isoformat(),
                "package_version": __version__,
                "failure_point": "analysis_pipeline"
            }
        }
```

## Error Handling

### Exception Classes

From the actual codebase:

```python
# From local_pulse/__init__.py
class LocalPulseError(Exception):
    """Base exception for Local Pulse module."""
    pass

# From local_pulse/services/poster_detection.py
class PosterDetectionError(Exception):
    """Exception for poster detection errors."""
    pass

# From local_pulse/services/llm_interpret_poster_and_create_json.py
class MultimodalInferenceError(Exception):
    """Exception for multimodal inference errors."""
    pass

# From local_pulse/utils/image_processing.py
class ImageError(Exception):
    """Exception for image processing errors."""
    pass
```

### Graceful Fallback

The system implements graceful fallback when poster detection fails:

```python
# From detect_and_extract_posters function
if config.get('graceful_fallback', True):
    logger.info("🔄 Falling back to full image analysis")
    return [image]  # Use full image if no posters detected
else:
    raise PosterDetectionError(f"Poster detection failed: {e}")
```

## Data Enhancement

### Text Normalization

Actual implementation from the codebase:

```python
def enhance_event_data(data: Dict[str, Any]) -> Dict[str, Any]:
    """Enhance and normalize the extracted event data."""
    enhanced = data.copy()

    # Clean and normalize text fields
    enhanced['eventName'] = normalize_text(enhanced.get('eventName'))
    if enhanced.get('venue') and isinstance(enhanced['venue'], dict):
        enhanced['venue']['name'] = normalize_text(enhanced['venue'].get('name'))
        enhanced['venue']['address'] = normalize_text(enhanced['venue'].get('address'))
    enhanced['qrCodeURL'] = normalize_url(enhanced.get('qrCodeURL'))
    enhanced['fullExtractedText'] = normalize_text(enhanced.get('fullExtractedText'))

    # Clean arrays
    enhanced['artists'] = [normalize_text(artist) for artist in enhanced.get('artists', []) if normalize_text(artist)]
    enhanced['sponsors'] = [normalize_text(sponsor) for sponsor in enhanced.get('sponsors', []) if normalize_text(sponsor)]

    # Add confidence score
    enhanced['extractionConfidence'] = calculate_confidence_score(enhanced)

    return enhanced

def normalize_text(text: Any) -> Optional[str]:
    """Normalize text fields."""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    return text if text else None

def normalize_url(url: Any) -> Optional[str]:
    """Normalize URL format."""
    if not url or not isinstance(url, str):
        return None

    url = url.strip()
    if url.startswith(('http://', 'https://', 'www.')):
        return url
    return None
```

## Actual Performance Characteristics

Based on the real implementation and logging:

- **Poster Detection**: 1-3 seconds (Replicate API call)
- **LLM Analysis**: 2-5 seconds (OpenRouter API call)
- **Total Processing**: 3-8 seconds end-to-end
- **Success Rate**: Depends on image quality and poster clarity
- **Fallback Mechanism**: Uses full image if poster detection fails

## Real Configuration Examples

### Basic Usage

```python
import local_pulse

# Uses default configuration from config.py
result = await local_pulse.analyze_poster("poster.jpg")
```

### Custom Configuration

```python
# Override specific parameters
result = await local_pulse.analyze_poster(
    "poster.jpg",
    confidence_threshold=0.6,
    max_tokens=4000,
    temperature=0.2,
    verbose=True
)
```

### Environment Variables

```bash
# Required
OPENROUTER_API_KEY=sk-or-v1-your-key
REPLICATE_API_KEY=r8_your-key

# Optional overrides
CONFIDENCE_THRESHOLD=0.6
MAX_TOKENS=4000
TEMPERATURE=0.1
```
