# Event Poster Processing Pipeline - Dual Provider Architecture

An intelligent end-to-end AI system for automatically identifying, reading, and understanding event posters from user-submitted photographs using a **dual-provider architecture** optimized for both performance and cost.

## 🎯 Overview

This pipeline processes event poster images through multiple stages using a **hybrid AI approach**:

**Pre-processing Stage (CPU-based)**: 0. **Image Validation & Quality Control** - Multi-stage CPU validation to filter low-quality images

**Main Processing Stage (Dual AI Providers)**:

1. **Poster Detection & Segmentation** - Hugging Face YOLO models (100x cheaper, 10x faster)
2. **Perspective Correction** - OpenCV-based image processing
3. **Multi-modal Analysis** - Portkey LLM Gateway (flexible provider switching with observability)
4. **Validation & Aggregation** - Structured validation and final event compilation

## 🏗️ Dual Provider Architecture

The system uses **best-in-class AI providers** for each specific task:

- **🤗 Hugging Face**: Specialized YOLO models for object detection (`hustvl/yolos-tiny`)
- **🚪 Portkey**: Unified LLM gateway for multimodal analysis (`gemini-2.5-flash` primary, `gpt-4o-mini` fallback)

### Performance Benefits

- **Object Detection**: 100x cheaper and 10x faster than GPT-4V
- **Multimodal Analysis**: Built-in observability, cost monitoring, and automatic failover
- **Cost Optimization**: Each AI task uses the most efficient provider

## 🏗️ Architecture

```
app/                         # Main application directory
├── main.py                  # FastAPI application entry point
├── pipeline.py              # Dual-provider pipeline orchestrator
├── api/                     # API endpoints
│   └── v1/                  # API version 1
├── core/                    # Core infrastructure
│   ├── config.py            # Dual-provider configuration management
│   ├── monitoring.py        # Cost monitoring across all providers
│   ├── ai_interfaces.py     # Abstract AI provider interfaces
│   └── prompt_manager.py    # Advanced prompt system v3.0
├── providers/               # AI provider implementations
│   ├── huggingface_provider.py  # YOLO object detection
│   └── portkey_provider.py     # LLM multimodal analysis
├── processors/              # Specialized processing modules
│   ├── poster_detector.py   # Hugging Face YOLO integration
│   ├── image_processor.py   # OpenCV perspective correction
│   ├── multimodal_processor.py # Portkey LLM integration
│   └── validation_processor.py # Data validation
├── bots/                    # Telegram bot integration
│   ├── telegram_bot.py      # Bot application logic
│   └── bot_utils.py         # Response formatting utilities
├── validators/              # Image pre-processing validation
│   ├── image_validator.py   # Quality checks and filtering
│   └── hash_database.py     # Duplicate detection
└── models/                  # Pydantic data models
    └── models.py            # API and pipeline models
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
├── demo/                    # Demo scripts
└── fixtures/                # Test fixtures
docs/                        # Documentation
static/                      # Static assets
```

### Key Features

- **🔄 Dual Provider Architecture**: Hugging Face for object detection + Portkey for LLM analysis
- **🚀 Advanced Modular Prompt System v3.0**: Production-grade LLM prompts with 25+ field schema
- **⚡ Pre-processing Validation**: CPU-based quality filtering before expensive AI processing
- **🔍 Duplicate Detection**: SHA-256 and perceptual hash-based duplicate prevention
- **🧩 Modular Design**: Each processing step is a separate, configurable module
- **💰 Cost Monitoring**: Real-time tracking across all AI providers
- **⚡ Async Processing**: Non-blocking pipeline execution
- **📦 Batch Support**: Process multiple images concurrently
- **🛡️ Error Resilience**: Comprehensive error handling and fallbacks
- **🔐 Secure Configuration**: Environment-based secrets with Google Cloud integration
- **🤖 Telegram Bot**: Webhook-based conversational interface

## 🔧 Installation

```bash
# Install dependencies using Poetry
poetry install

# Activate the virtual environment
poetry shell
```

## 🔑 Environment Configuration

Create a `.env` file with the required API keys:

```env
# =============================================================================
# DUAL AI PROVIDER SETUP
# =============================================================================

# Hugging Face API Token (Required for YOLO-based poster detection)
# Get your token from: https://huggingface.co/settings/tokens
HUGGINGFACE_API_TOKEN="hf_your_token_here"

# Portkey API Configuration (Required for LLM-based content analysis)
# Get your API key from: https://portkey.ai/
PORTKEY_API_KEY="sk-your_portkey_key_here"

# Optional: Portkey configuration ID for routing/fallback setup
PORTKEY_CONFIG_ID="your_config_id"

# Optional: Custom Portkey endpoint (leave empty for default)
PORTKEY_BASE_URL=""

# =============================================================================
# TELEGRAM BOT (OPTIONAL)
# =============================================================================

# Get bot token from Telegram's @BotFather
TELEGRAM_BOT_TOKEN=""

# Generate a secure random string (32+ characters) for webhook security
TELEGRAM_SECRET_TOKEN=""

# Your application's public URL for webhook
BASE_WEBHOOK_URL="https://your-domain.com"

# =============================================================================
# GOOGLE CLOUD (OPTIONAL - FOR PRODUCTION)
# =============================================================================

# For production secret management and Firestore logging
GCP_PROJECT_ID=""
APP_ENV="local"  # or "production"
```

## 🚀 Usage

### API Server

```bash
poetry run uvicorn app.main:app --reload
```

### Direct Pipeline Usage

```python
from app.pipeline import EventPosterPipeline

# Basic usage with dual providers
pipeline = EventPosterPipeline()
result = await pipeline.process_image("path/to/image.jpg")
print(result)

# Advanced configuration
pipeline = EventPosterPipeline(
    poster_detector_config={"confidence_threshold": 0.7},
    multimodal_processor_config={"current_year": 2025},
    enable_preprocessing=True,
    enable_segmented_validation=True
)

# Batch processing
results = await pipeline.process_batch(["img1.jpg", "img2.jpg"])
```

### Custom Provider Configuration

```python
from app.providers import HuggingFaceProviderFactory, PortkeyProviderFactory

# Create custom providers
hf_factory = HuggingFaceProviderFactory(api_key="your_hf_token")
object_detector = hf_factory.create_object_detector({
    "model": "hustvl/yolos-tiny",
    "confidence_threshold": 0.8
})

pk_factory = PortkeyProviderFactory(api_key="your_portkey_key")
multimodal_analyzer = pk_factory.create_multimodal_analyzer({
    "model": "gemini-2.5-flash",
    "temperature": 0.1
})

# Use with pipeline
pipeline = EventPosterPipeline(
    object_detection_provider=object_detector,
    multimodal_analysis_provider=multimodal_analyzer
)
```

### Modular Component Usage

```python
from app.processors import PosterDetector, MultiModalProcessor
from app.providers import HuggingFaceProviderFactory, PortkeyProviderFactory

# Use individual processors with specific providers
hf_factory = HuggingFaceProviderFactory(api_key="your_hf_token")
detector_provider = hf_factory.create_object_detector({"model": "hustvl/yolos-tiny"})
detector = PosterDetector(object_detector_provider=detector_provider)
posters = await detector.detect_posters("image.jpg")

pk_factory = PortkeyProviderFactory(api_key="your_portkey_key")
analyzer_provider = pk_factory.create_multimodal_analyzer({"model": "gemini-2.5-flash"})
multimodal = MultiModalProcessor(multimodal_analyzer_provider=analyzer_provider)
event_data = await multimodal.analyze_poster(posters[0])
```

## 🌐 API Endpoints

- `POST /process-image` - Process a single image
- `POST /process-batch` - Process multiple images
- `GET /health` - Health check with provider status
- `GET /pipeline-info` - Pipeline configuration info
- `GET /monitoring/status` - Cost monitoring across all providers
- `GET /monitoring/logs` - API usage logs
- `POST /monitoring/budget` - Update budget settings

### Telegram Bot Endpoints

- `POST /api/v1/telegram/webhook/{secret_token}` - Telegram webhook endpoint

## 📊 Comprehensive Event Data Schema

The v3.0 system extracts detailed event information with 25+ fields:

- **Basic Info**: Event name, categories, artists
- **Venue**: Name and address with geolocation
- **Date/Time**: ISO start/end dates, recurrence patterns, time information
- **Pricing**: Amount, currency, free events, ticketing platforms
- **Contact**: Website, email, social media handles
- **Content**: Full text extraction, language detection, QR codes
- **Quality**: Extraction confidence scoring and validation metrics

## 🛠️ Development

```bash
# Run tests
poetry run pytest

# Test specific components
poetry run pytest tests/unit/test_providers.py
poetry run pytest tests/integration/test_dual_providers.py

# Format code
poetry run black app/

# Type checking
poetry run mypy app/

# Lint code
poetry run flake8 app/
```

## 💰 Cost Monitoring

The system provides real-time cost tracking across both AI providers:

- **Hugging Face**: Cost per inference (~$0.0001 per detection)
- **Portkey**: Cost per 1K tokens (~$0.001 for Gemini 2.5 Flash)
- **Budget Alerts**: Configurable thresholds and notifications
- **Usage Analytics**: Detailed breakdowns by provider and model

## 📚 Documentation

- [Architecture](docs/ARCHITECTURE.md) - Detailed system architecture
- [Dual Provider Implementation](docs/DUAL_PROVIDER_IMPLEMENTATION.md) - AI provider details
- [Preprocessing Pipeline](docs/PREPROCESSING_PIPELINE.md) - Image validation
- [Telegram Bot](docs/TELEGRAM_BOT.md) - Bot implementation guide
- [Secrets Management](docs/SECRETS_MANAGEMENT.md) - Security configuration
- [Deployment](docs/DEPLOYMENT.md) - Production deployment guide

## 🔐 Security

- **Zero Hardcoded Secrets**: All API keys loaded from environment
- **Production Secret Management**: Google Secret Manager integration
- **Secure Webhooks**: Token-based webhook validation
- **Environment Parity**: Consistent config across dev/prod

## 🚀 Performance

- **Object Detection**: ~100x cheaper than GPT-4V, ~10x faster
- **Multimodal Analysis**: Automatic failover and load balancing
- **Async Processing**: Non-blocking operations throughout
- **Batch Processing**: Concurrent image processing with semaphores
- **Cost Optimization**: Best provider for each AI task

## 📄 License

MIT License - see LICENSE file for details.

---

**Built with ❤️ using the best AI providers for each task**
