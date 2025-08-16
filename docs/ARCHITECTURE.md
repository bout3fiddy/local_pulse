# Architecture Documentation

## 📁 Project Structure

The Event Poster Processing Pipeline has been refactored into a clean, modular architecture:

```
local_pulse/
├── app/                          # Main application package
│   ├── __init__.py              # Package exports
│   ├── pipeline.py              # Main pipeline orchestrator
│   ├── processors/              # Processing modules
│   │   ├── __init__.py
│   │   ├── poster_detector.py   # YOLO-based poster detection
│   │   ├── image_processor.py   # Perspective correction & enhancement
│   │   ├── multimodal_processor.py # LLM-based multimodal analysis
│   │   └── validation_processor.py # Quality validation
│   ├── providers/               # AI provider implementations
│   │   ├── __init__.py
│   │   ├── huggingface_provider.py  # Hugging Face YOLO provider
│   │   └── portkey_provider.py      # Portkey LLM provider
│   └── core/                    # Core infrastructure
│       ├── __init__.py
│       ├── config.py            # Configuration management
│       ├── ai_interfaces.py     # Provider interfaces
│       └── prompt_manager.py    # Prompt management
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

**MultiModalProcessor** (`multimodal_processor.py`)

- Multi-language text analysis and OCR
- Structured data extraction using LLM via Portkey
- Data validation and normalization
- Confidence scoring and completeness assessment

**ValidationProcessor** (`validation_processor.py`)

- Image quality assessment
- Duplicate detection using perceptual hashing
- Pre-processing validation
- Quality enhancement

### 2. **AI Provider Integration** (`providers/`)

**HuggingFaceProvider** (`huggingface_provider.py`)

- YOLO-based object detection for poster segmentation
- Async API integration
- Standardized response formatting
- Error handling and retry logic

**PortkeyProvider** (`portkey_provider.py`)

- LLM multimodal analysis via Portkey gateway
- Multiple provider support (Gemini, GPT-4, Claude)
- Built-in observability and failover
- Structured prompt engineering

### 3. **Core Infrastructure** (`core/`)

**Configuration Management** (`config.py`)

- Dual-provider API key management
- Environment-aware secret loading
- Production-ready security practices

**AI Interfaces** (`ai_interfaces.py`)

- Abstract provider interfaces
- Standardized response formats
- Provider-agnostic error handling

## 🔄 Data Flow

```mermaid
graph TD
    A[Input Image] --> B[PosterDetector]
    B --> C[Multiple Poster Crops]
    C --> D[ImageProcessor]
    D --> E[Corrected Images]
    E --> F[MultiModalProcessor]
    F --> G[Structured Event Data]

    B -.-> H[HuggingFace YOLO]
    F -.-> I[Portkey LLM Gateway]

    I -.-> J[Gemini]
    I -.-> K[GPT-4]
    I -.-> L[Claude]
```

## 🎯 Key Design Principles

### 1. **Separation of Concerns**

Each module has a single, well-defined responsibility:

- Detection, processing, and analysis are separate
- AI providers are abstracted and interchangeable
- Configuration is centralized and secure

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

### 4. **Provider Flexibility**

- Abstract interfaces for easy provider switching
- Built-in observability through Portkey
- Optimized cost through specialized providers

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

### **Provider Interface Pattern**

All AI providers follow consistent interfaces:

```python
class ObjectDetectionProvider:
    async def detect_objects(self, image_data, confidence_threshold, max_detections):
        # Return standardized AIResponse
        pass

class MultiModalProvider:
    async def analyze_image_with_prompt(self, image_data, prompt, temperature, max_tokens):
        # Return standardized AIResponse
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

### **Observability**

- Built-in provider observability via Portkey
- Comprehensive error handling and logging
- Performance metrics and debugging

## 🚀 Usage Examples

### **Basic Pipeline Usage**

```python
from app.pipeline import EventPosterPipeline

# Initialize with default configuration
pipeline = EventPosterPipeline()

# Process single image
result = await pipeline.process_image("poster.jpg", user_id="user123")
print(f"Found {len(result['events'])} events")
```

### **Advanced Configuration**

```python
from app.pipeline import EventPosterPipeline

# The pipeline automatically configures providers from settings
pipeline = EventPosterPipeline()

# Configuration is handled via environment variables and config.py
# HUGGINGFACE_API_TOKEN for object detection
# PORTKEY_API_KEY for multimodal analysis
```

### **Direct Processor Usage**

```python
from app.processors import PosterDetector, MultiModalProcessor

# Use processors independently
detector = PosterDetector(object_detector_provider)
posters = await detector.detect_posters("image.jpg")

multimodal = MultiModalProcessor(multimodal_analyzer_provider)
analysis = await multimodal.analyze_poster(posters[0])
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

### **Pipeline Information**

```python
# Get pipeline configuration info
info = pipeline.get_pipeline_info()
print(f"Features: {info['features']}")
print(f"Workflow: {info['workflow']}")
```

This modular architecture provides a solid foundation for maintaining, extending, and scaling the Event Poster Processing Pipeline with dual-provider optimization and comprehensive error handling.
