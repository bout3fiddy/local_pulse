# Local Pulse - Product Overview

## Executive Summary

Local Pulse is an AI-powered event poster analysis system that extracts structured event information from poster images using computer vision and large language models. The system operates as both a Python module and a WhatsApp bot, providing multiple interfaces for event data extraction and search.

**Current Version:** 3.0.0  
**Status:** Production-ready with active deployment capabilities  
**Architecture:** Modular, database-free core with optional cloud storage integration

## Core Value Proposition

**Problem Solved:** Manual extraction of event information from posters is time-consuming and error-prone. Event organizers, venues, and attendees need a fast, accurate way to digitize poster content into searchable, structured data.

**Solution:** Automated AI pipeline that:

- Detects poster regions in complex images using Grounding DINO
- Extracts event details using multimodal LLMs (OpenRouter)
- Provides conversational interfaces via WhatsApp
- Offers programmatic access via Python API
- Stores and searches events via cloud database integration

## System Architecture

### Full Agentic Architecture

Local Pulse uses a **Full Agentic Commitment** architecture where all operations are orchestrated through an intelligent LangGraph agent:

```
User Request → Agent Brain → Tool Selection → Execution → Response
      ↓            ↓              ↓              ↓           ↓
   WhatsApp    LangGraph    Dynamic Tools   Business Logic  Natural Language
```

### Key Components

1. **Agent Layer** (`agent/`)

   - **Tools** (`agent/tools/`): Self-contained business logic modules

     - `analysis.py`: Poster detection (Grounding DINO) + multimodal analysis (OpenRouter LLM)
     - `enrichment.py`: Web research (Tavily) + AI synthesis + query generation
     - `conversation.py`: Query parsing + event search + response generation
     - `cache.py`: Firestore caching utilities

   - **Graphs** (`agent/graphs/`): LangGraph state machines for reasoning

     - Event discovery graph with dynamic tool selection
     - Research agent for advanced information gathering

   - **API** (`agent/api.py`): Simple functions hiding graph complexity

2. **WhatsApp Bot Application** (`app/main.py`)

   - FastAPI-based webhook handler
   - Routes requests to agent for processing
   - Background task processing via agent
   - Twilio integration for messaging

3. **Data Storage** (Firestore + GCS)
   - Event database with advanced filtering
   - Cached venue and artist information
   - Image storage in Google Cloud Storage
   - Event statistics and analytics

## Current Feature Set

### Core Functionality

- ✅ **Poster Detection**: Automatic poster region identification in complex images
- ✅ **Event Extraction**: Structured data extraction (name, venue, date, time, artists, price)
- ✅ **Multi-format Input**: URLs, local files, directories
- ✅ **JSON Output**: Standardized event schema with confidence scoring
- ✅ **Batch Processing**: Directory-level processing with progress tracking

### WhatsApp Bot Interface

- ✅ **Image Analysis**: Send poster images for automatic analysis
- ✅ **Conversational Queries**: Ask about events ("What's happening this weekend?")
- ✅ **Event Search**: Filter by venue, artist, date, price, genre
- ✅ **Background Processing**: Async analysis with status updates
- ✅ **Error Handling**: Graceful failure with helpful messages

### Developer Interface

- ✅ **Python Module**: Importable `local_pulse` package
- ✅ **Command Line Tools**: Complete pipeline and individual service scripts
- ✅ **Configuration System**: Environment-based and parameter-based config
- ✅ **Comprehensive Logging**: Detailed progress and performance tracking

### Infrastructure & Deployment

- ✅ **Railway Deployment**: 30-second production deployments
- ✅ **Docker Support**: Containerized application with health checks
- ✅ **GCP Integration**: Cloud Storage and Firestore for persistence
- ✅ **Local Development**: Complete dev environment with ngrok tunneling

## Technical Specifications

### Dependencies & Integrations

**AI/ML Services:**

- **OpenRouter**: Multimodal LLM analysis (Gemini 2.5 Flash Lite, Claude 3.5 Sonnet, GPT-4V)
- **Replicate**: Grounding DINO object detection
- **OpenCV**: Image processing and manipulation

**Infrastructure:**

- **Google Cloud Platform**: Storage (GCS) and Database (Firestore)
- **Twilio**: WhatsApp messaging integration
- **Railway**: Production deployment platform
- **FastAPI**: Web application framework
- **Poetry**: Dependency management

**Core Libraries:**

- **Python 3.9+**: Runtime environment
- **NumPy**: Array operations
- **aiohttp**: Async HTTP client
- **scikit-learn**: CPU-based refinement algorithms

### Data Schema

**Event Structure:**

```json
{
  "eventName": "string",
  "artists": ["string"],
  "venue": {
    "name": "string",
    "address": "string",
    "locationDetails": "string"
  },
  "date": {
    "rawText": "string",
    "startDate_iso_8601": "YYYY-MM-DD",
    "endDate_iso_8601": "YYYY-MM-DD"
  },
  "time": {
    "rawText": "string",
    "startTime_24h": "HH:MM",
    "endTime_24h": "HH:MM"
  },
  "price": {
    "rawText": "string",
    "priceRange": [min, max],
    "currency": "string",
    "isFree": boolean
  },
  "extractionConfidence": 0.0-1.0,
  "fullExtractedText": "string"
}
```

### Performance Characteristics

**Processing Times:**

- Single poster analysis: 3-8 seconds
- Poster detection: 1-3 seconds
- LLM analysis: 2-5 seconds
- Batch processing: ~5 seconds per image

**Accuracy Metrics:**

- Poster detection success rate: ~95%
- Event extraction success rate: ~85%
- Confidence scoring: 0.0-1.0 based on completeness

## Current Deployment State

### Production Environment

- **Platform**: Railway (railway.app)
- **Deployment Time**: 30 seconds - 2 minutes
- **Auto-scaling**: Supported
- **Health Monitoring**: `/health` endpoint
- **Environment**: Production-ready with comprehensive error handling

### Cost Structure (Monthly Estimates)

- **Railway Hosting**: $20 (Pro plan)
- **OpenRouter API**: $0.50-2.00
- **Replicate API**: $0.10-1.00
- **GCP Services**: $0.02-0.60
- **Twilio WhatsApp**: Free (sandbox)
- **Total**: ~$20.62-23.60

### API Keys Required

- `OPENROUTER_API_KEY`: Multimodal LLM analysis
- `REPLICATE_API_KEY`: Poster detection
- `TWILIO_ACCOUNT_SID` & `TWILIO_AUTH_TOKEN`: WhatsApp integration
- `GCP_PROJECT_ID` & service account: Cloud storage/database
- `GOOGLE_APPLICATION_CREDENTIALS_JSON`: Railway-specific GCP auth

## Usage Patterns

### Python Module Usage

```python
import local_pulse

# Basic usage
result = await local_pulse.analyze_poster("path/to/poster.jpg")

# Advanced configuration
result = await local_pulse.analyze_poster(
    image_path="poster.jpg",
    confidence_threshold=0.6,
    max_tokens=4000,
    temperature=0.1,
    openrouter_model="anthropic/claude-3.5-sonnet"
)
```

### Command Line Usage

```bash
# Complete pipeline
python e2e_pipeline.py "./images/poster.jpg"

# Poster detection only
python scripts/identify_posters.py "poster.jpg" --output ./segments

# LLM analysis only
python scripts/infer.py "poster.jpg" --pretty
```

### WhatsApp Bot Usage

1. Send poster image → Automatic analysis with conversational response
2. Text queries → "What electronic music events are happening this weekend?"
3. Venue searches → "Events at Paradiso"
4. Free event searches → "Free events in Amsterdam"

## Development Workflow

### Local Development

```bash
# Complete local environment setup
./dev_local.sh
```

This script:

- Validates prerequisites and API keys
- Installs dependencies with Poetry
- Starts FastAPI server with hot reload
- Launches ngrok tunnel for webhook testing
- Provides webhook URLs for Twilio configuration

### Production Deployment

```bash
# One-command deployment
./deploy.sh --setup-env

# Quick redeployment
./quick_deploy.sh
```

### Testing Infrastructure

- **Unit Tests**: Core functionality testing
- **Integration Tests**: End-to-end pipeline validation
- **Functional Tests**: WhatsApp bot interaction testing
- **Test Coverage**: Comprehensive service and utility testing

## Current Limitations & Constraints

### Technical Limitations

1. **API Dependencies**: Requires external services (OpenRouter, Replicate)
2. **Processing Speed**: 3-8 seconds per image (API-bound)
3. **Batch Processing**: Sequential processing to respect API limits
4. **Language Support**: Primarily English-optimized prompts

### Infrastructure Constraints

1. **Single Deployment**: Railway-focused deployment (though Docker-ready)
2. **GCP Dependency**: Storage and database tied to Google Cloud
3. **WhatsApp Sandbox**: Limited to approved test numbers in development

### Data Constraints

1. **No Persistent Cache**: Each analysis hits external APIs
2. **Image Size Limits**: Practical limits based on API constraints
3. **Structured Output**: Fixed JSON schema (though extensible)

## Quality Assurance & Error Handling

### Robust Error Handling

- **Graceful Fallbacks**: Full image analysis when poster detection fails
- **API Resilience**: Comprehensive error catching and logging
- **Validation Layers**: Input validation, schema validation, confidence scoring
- **User Feedback**: Clear error messages and processing status

### Logging & Monitoring

- **Comprehensive Logging**: Every processing step logged with context
- **Performance Tracking**: Processing time measurement and reporting
- **API Call Logging**: Request/response size and timing tracking
- **Health Checks**: Application health monitoring endpoints

## Extension Points & Architecture Benefits

### Modular Design

- **Service Separation**: Clear boundaries between detection, analysis, and storage
- **Configuration System**: Environment-based and parameter-based configuration
- **Provider Abstraction**: Easy to swap LLM providers or detection models

### Extensibility

- **New Input Sources**: Easy to add URL processing, email attachments, etc.
- **Additional Output Formats**: CSV, XML, or custom formats
- **New Interfaces**: Slack bot, Discord bot, web interface
- **Enhanced Analysis**: Additional data extraction (social media links, ticket URLs)

## Version History & Evolution

### v3.0.0 (Current)

- Advanced bounding box refinement with CPU-based post-processing
- Modular architecture with clean service separation
- Comprehensive configuration system
- Extensive testing suite
- Railway deployment optimization

### v2.x

- WhatsApp bot integration
- Conversational query support
- Firestore database integration
- Background task processing

### v1.x

- Core poster detection and analysis
- Python module structure
- Basic command-line tools

## Success Metrics & KPIs

### Technical Performance

- **Processing Success Rate**: 85%+ successful event extractions
- **Response Time**: <10 seconds end-to-end processing
- **Uptime**: 99%+ availability (Railway platform)
- **API Cost Efficiency**: <$25/month for moderate usage

### User Experience

- **WhatsApp Response Time**: <30 seconds for poster analysis
- **Conversational Query Accuracy**: High relevance in search results
- **Error Recovery**: Clear feedback and guidance for failed analyses

## Future Considerations

While this document focuses on current state, the architecture supports:

- **Multi-language Support**: Internationalized prompts and responses
- **Real-time Processing**: WebSocket connections for live updates
- **Advanced Analytics**: Event trend analysis and recommendations
- **Integration APIs**: Third-party calendar and ticketing system integration
- **Mobile SDK**: Native mobile app integration capabilities
