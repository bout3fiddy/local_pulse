# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.1.0] - 2025-01-XX

### 🗑️ Removed - Cost Monitoring System

#### Complete Removal of Monitoring Features

- **Removed all cost monitoring and budget tracking functionality**
- **Removed Firestore integration** for cost data persistence
- **Removed monitoring API endpoints** (`/monitoring/*`)
- **Removed monitoring dashboard** web interface
- **Cleaned up all telemetry and budget-related code**

#### Simplified Architecture

- **Focus on core AI processing** without monitoring overhead
- **Reduced dependencies** (removed google-cloud-firestore)
- **Streamlined codebase** for better maintainability
- **Built-in observability** through Portkey gateway only

## [2.0.0] - 2025-08-14

### 🎯 Added - Dual Provider Architecture

#### Core AI Architecture

- **Hugging Face Integration** for YOLO-based poster detection (100x cheaper, 10x faster)
- **Portkey Integration** for LLM multimodal analysis with built-in observability
- **Abstract provider interfaces** for easy switching between AI services
- **Optimized performance** using specialized providers for each task

#### Provider Implementations

- **HuggingFace Provider** (`app/providers/huggingface_provider.py`)

  - YOLO object detection for poster segmentation
  - Async API integration with standardized responses
  - Error handling and retry logic

- **Portkey Provider** (`app/providers/portkey_provider.py`)
  - LLM multimodal analysis via Portkey gateway
  - Multi-provider support (Gemini, GPT-4, Claude)
  - Built-in observability and automatic failover

#### Processing Pipeline

- **Poster Detection** using specialized YOLO models
- **Image Processing** with perspective correction and enhancement
- **Multimodal Analysis** for comprehensive text and visual understanding
- **Validation and Quality Assessment** throughout the pipeline
- **Batch Processing** support for multiple images
  - Auto-refresh every 30 seconds

#### Enhanced Pipeline Integration

- **Async pipeline processing** with cost tracking
- **User ID support** for multi-tenant cost attribution
- **Automatic cost logging** for all API calls
- **Error handling** with cost tracking for failed requests

### 🔧 Changed

#### Breaking Changes

- **`pipeline.process_image()`** is now async and requires `await`
- **API client initialization** required before use
- **Firestore credentials** must be configured

#### Enhanced Features

- **Health check endpoint** now includes monitoring status
- **API documentation** updated with monitoring endpoints
- **Error handling** improved with cost tracking integration

### 🔧 Configuration

#### New Environment Variables

- `PORTKEY_API_KEY` - API key for LLM gateway (Portkey)
- `HUGGINGFACE_API_TOKEN` - API token for object detection (Hugging Face)
- `PORTKEY_CONFIG_ID` - Optional routing configuration for Portkey

#### Default Budget Settings

- Hourly budget: $1.00
- Daily budget: $10.00
- Monthly budget: $100.00
- Monitoring interval: 5 minutes
- Price refresh interval: 24 hours

### 📊 Cost Calculation

#### Replicate/Hugging Face APIs

```
cost = inference_time_seconds × price_per_second
```

#### Gemini API

```
cost = (input_tokens × input_price) + (output_tokens × output_price)
```

### 🔒 Security

- **API keys** stored securely in environment variables
- **Firestore credentials** properly configured and validated
- **Input validation** on all monitoring endpoints
- **No sensitive data** logged in transaction records

### 📝 Documentation

- **Updated README** with monitoring system documentation
- **API documentation** enhanced with monitoring endpoints
- **Migration guide** provided for existing users
- **Comprehensive docstrings** added to all new code

### 🧪 Testing

- **Manual testing procedures** documented
- **API testing examples** provided
- **Dashboard testing** scenarios included
- **Budget breach testing** procedures outlined

### 🚀 Performance

- **Zero additional infrastructure** required
- **Asynchronous processing** for minimal performance impact
- **Efficient Firestore queries** with proper indexing
- **Background monitoring** without blocking main application

### 📈 Benefits

1. **Cost Control**: Prevents runaway costs with automatic monitoring
2. **Real-time Visibility**: Immediate insight into API usage and costs
3. **Automated Alerts**: Proactive notification of budget breaches
4. **Flexible Management**: Web dashboard for easy configuration
5. **Comprehensive Tracking**: Detailed breakdown by API service
6. **Zero Infrastructure**: Runs entirely within main application

### 🔄 Migration Guide

For existing users upgrading to v2.0.0:

1. **Update environment variables**:

   ```env
   PORTKEY_API_KEY=your_portkey_api_key
   HUGGINGFACE_API_TOKEN=your_huggingface_token
   PORTKEY_CONFIG_ID=optional_routing_config
   ```

2. **Modify code to use async pipeline**:

   ```python
   # Before
   result = pipeline.process_image("image.jpg")

   # After
   result = await pipeline.process_image("image.jpg")
   ```

3. **Configure budget settings** via dashboard or API:

   ```bash
   curl -X PUT http://localhost:8000/monitoring/budget \
     -H "Content-Type: application/json" \
     -d '{"hourly_budget_usd": 2.0, "daily_budget_usd": 20.0}'
   ```

4. **Access monitoring dashboard** by opening `monitoring_dashboard.html` in browser

### 🎯 Next Steps

1. **Deploy to staging** for comprehensive testing
2. **Configure Firestore** credentials and permissions
3. **Set up alert email** configuration
4. **Monitor initial usage** and adjust budgets accordingly
5. **Train team** on dashboard usage and monitoring procedures

---

## [1.0.0] - 2025-08-13

### 🎯 Added - Initial Release

#### Core Pipeline

- **Event Poster Processing Pipeline** with four-step processing
- **YOLO-based poster detection** and segmentation
- **OpenCV perspective correction** for skewed images
- **TrOCR text recognition** for poster content extraction
- **Gemini-powered data extraction** for structured event information

#### API Server

- **FastAPI-based REST API** with automatic documentation
- **Single and batch image processing** endpoints
- **Health check and monitoring** endpoints
- **CORS support** for web interface integration

#### Web Interface

- **Interactive web dashboard** for API testing
- **Image upload and preview** functionality
- **Real-time processing results** display
- **Batch processing support**

#### Deployment

- **Docker containerization** with multi-stage builds
- **Docker Compose** configuration for easy deployment
- **Environment-based configuration** management
- **Health checks** and monitoring integration

#### Documentation

- **Comprehensive README** with setup instructions
- **API documentation** with examples
- **Deployment guide** for production environments
- **Testing procedures** and examples
