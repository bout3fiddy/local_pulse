# Architecture Documentation

## 📁 Project Structure

The Event Poster Processing Pipeline has been refactored into a clean, modular architecture:

```
local_pulse/
├── src/                          # Main source package
│   ├── __init__.py              # Package exports
│   ├── pipeline.py              # Main pipeline orchestrator
│   ├── processors/              # Processing modules
│   │   ├── __init__.py
│   │   ├── poster_detector.py   # YOLO-based poster detection
│   │   ├── image_processor.py   # Perspective correction & enhancement
│   │   ├── ocr_processor.py     # TrOCR text extraction
│   │   └── event_data_extractor.py # Gemini-based data extraction
│   ├── services/                # External API clients
│   │   ├── __init__.py
│   │   ├── replicate_client.py  # Replicate API client
│   │   └── gemini_client.py     # Google Gemini client
│   └── core/                    # Core infrastructure
│       ├── __init__.py
│       └── monitoring.py        # Cost monitoring system
├── api/                         # REST API endpoints
│   ├── __init__.py
│   └── v1/
│       ├── __init__.py
│       └── monitoring.py        # Monitoring API endpoints
├── pipeline.py                  # Backward compatibility entry point
├── main.py                     # FastAPI application
├── models.py                   # Pydantic data models
├── config.py                   # Configuration management
├── utils.py                    # Utility functions
├── test_pipeline.py            # Testing utilities
├── run.py                      # Application runner
└── ...                         # Documentation, config files, etc.
```

## 🏗️ Architecture Overview

### 1. **Modular Processing Pipeline** (`src/`)

The core pipeline has been decomposed into specialized, reusable modules:

#### **Pipeline Orchestrator** (`src/pipeline.py`)

- Coordinates the four-step processing workflow
- Manages async operations and error handling
- Provides batch processing capabilities
- Includes performance monitoring and quality scoring

#### **Processing Modules** (`src/processors/`)

**PosterDetector** (`poster_detector.py`)

- YOLO-based poster detection and segmentation
- Configurable confidence thresholds
- Automatic fallback mechanisms
- Bounding box validation and cropping

**ImageProcessor** (`image_processor.py`)

- Perspective correction using OpenCV
- Image enhancement for better OCR
- Automatic corner detection
- Quality assessment and resizing

**OCRProcessor** (`ocr_processor.py`)

- TrOCR-based text extraction
- Image preprocessing for OCR accuracy
- Fallback OCR with different preprocessing
- Text quality scoring and validation

**EventDataExtractor** (`event_data_extractor.py`)

- Multi-language text analysis
- Structured data extraction using Gemini AI
- Data validation and normalization
- Confidence scoring and completeness assessment

### 2. **External Service Integration** (`src/services/`)

**ReplicateClient** (`replicate_client.py`)

- Unified client for YOLO and TrOCR models
- Automatic usage metrics extraction
- Cost calculation and monitoring
- Error handling and retry logic

**GeminiClient** (`gemini_client.py`)

- Google Gemini API integration
- Token counting for cost calculation
- Structured prompt engineering
- Response parsing and validation

### 3. **Core Infrastructure** (`src/core/`)

**Monitoring Service** (`monitoring.py`)

- Real-time cost tracking
- Budget breach detection
- Background monitoring loops
- Firestore integration for data persistence

### 4. **API Layer** (`api/`)

**Monitoring API** (`api/v1/monitoring.py`)

- RESTful endpoints for cost management
- Budget configuration
- Usage statistics and reporting
- Alert testing and management

## 🔄 Data Flow

```mermaid
graph TD
    A[Input Image] --> B[PosterDetector]
    B --> C[Multiple Poster Crops]
    C --> D[ImageProcessor]
    D --> E[Corrected Images]
    E --> F[OCRProcessor]
    F --> G[Extracted Text]
    G --> H[EventDataExtractor]
    H --> I[Structured Event Data]

    B -.-> J[ReplicateClient]
    F -.-> J
    H -.-> K[GeminiClient]

    J -.-> L[Monitoring Service]
    K -.-> L
    L --> M[Cost Tracking]
```

## 🎯 Key Design Principles

### 1. **Separation of Concerns**

Each module has a single, well-defined responsibility:

- Detection, processing, OCR, and extraction are separate
- External API clients are isolated
- Monitoring is handled independently

### 2. **Configurability**

All processors accept configuration parameters:

```python
pipeline = EventPosterPipeline(
    poster_detector_config={"confidence_threshold": 0.7},
    ocr_processor_config={"enhance_before_ocr": True},
    # ... other configs
)
```

### 3. **Error Resilience**

- Each module handles its own errors gracefully
- Fallback mechanisms at every step
- Comprehensive logging and monitoring

### 4. **Cost Awareness**

- Every API call is automatically tracked
- Real-time cost calculation
- Budget breach prevention

### 5. **Async-First Design**

- All I/O operations are asynchronous
- Concurrent processing for batch operations
- Non-blocking pipeline execution

## 🔧 Module Interfaces

### **Processor Interface Pattern**

All processors follow a consistent interface:

```python
class ProcessorBase:
    def __init__(self, **config):
        # Initialize with configuration
        pass

    async def process(self, input_data, user_id=None):
        # Main processing method
        pass

    def get_processor_stats(self):
        # Return configuration and statistics
        pass
```

### **Client Interface Pattern**

All API clients follow a consistent interface:

```python
class ClientBase:
    def __init__(self, api_key):
        # Initialize with credentials
        pass

    async def predict(self, input_data, user_id=None):
        # Make API call with monitoring
        pass

    def _extract_usage_metrics(self, response):
        # Extract cost-relevant metrics
        pass
```

## 📊 Benefits of the New Architecture

### **Maintainability**

- Clear module boundaries
- Easy to locate and modify specific functionality
- Reduced coupling between components

### **Testability**

- Each module can be tested independently
- Mock external dependencies easily
- Focused unit tests for each component

### **Extensibility**

- Add new processors without modifying existing code
- Support new AI providers by adding clients
- Easy to add new processing steps

### **Performance**

- Async processing throughout
- Configurable batch processing
- Efficient resource utilization

### **Monitoring**

- Comprehensive cost tracking
- Real-time performance metrics
- Detailed error reporting and debugging

## 🚀 Usage Examples

### **Basic Pipeline Usage**

```python
from pipeline import EventPosterPipeline

# Initialize with default configuration
pipeline = EventPosterPipeline()

# Process single image
result = await pipeline.process_image("poster.jpg", user_id="user123")
print(f"Found {len(result['events'])} events")
```

### **Advanced Configuration**

```python
from src.pipeline import EventPosterPipeline

# Custom configuration for each processor
pipeline = EventPosterPipeline(
    poster_detector_config={
        "confidence_threshold": 0.7,
        "min_poster_size": 150
    },
    image_processor_config={
        "blur_kernel_size": 3,
        "canny_low_threshold": 30
    },
    ocr_processor_config={
        "enhance_before_ocr": True,
        "min_text_length": 10
    },
    event_extractor_config={
        "confidence_threshold": 0.8,
        "supported_languages": ["en", "es", "fr"]
    }
)
```

### **Direct Processor Usage**

```python
from src.processors import PosterDetector, OCRProcessor

# Use processors independently
detector = PosterDetector(confidence_threshold=0.8)
posters = await detector.detect_posters("image.jpg")

ocr = OCRProcessor(enhance_before_ocr=True)
text = await ocr.extract_text(posters[0])
```

### **Batch Processing**

```python
# Process multiple images
image_paths = ["poster1.jpg", "poster2.jpg", "poster3.jpg"]
results = await pipeline.process_batch(image_paths, user_id="user123")

print(f"Processed {results['total_images']} images")
print(f"Found {results['total_events']} total events")
```

## 🔍 Monitoring and Debugging

### **Pipeline Health Check**

```python
health = await pipeline.health_check()
print(f"Pipeline status: {health['pipeline']}")
```

### **Component Statistics**

```python
info = pipeline.get_pipeline_info()
print(f"Supported languages: {info['supported_languages']}")
print(f"Processor configs: {info['processors']}")
```

### **Cost Monitoring**

```python
from src.core.monitoring import monitoring_service

# Get current spend
hourly_spend = await monitoring_service.get_recent_spend(hours=1)
print(f"Hourly spend: ${hourly_spend:.4f}")
```

This modular architecture provides a solid foundation for maintaining, extending, and scaling the Event Poster Processing Pipeline while maintaining backward compatibility and comprehensive monitoring capabilities.
