# 🎯 Integrated Real-Time Cost Monitoring System

## 📋 Overview

This PR implements a comprehensive cost monitoring and budget management system for the Event Poster Processing API. The system provides real-time cost tracking, budget breach detection, and automated actions without requiring additional infrastructure.

## 🎯 Problem Statement

The application relies on multiple pay-per-use APIs (Replicate, Gemini, Hugging Face) with variable costs. Without proper monitoring, the application is vulnerable to uncontrolled cost escalation. This implementation provides automated cost tracking and budget enforcement.

## ✅ Solution Overview

### Architecture
- **Single Process Integration**: All monitoring runs within the main application using asyncio
- **Zero Additional Infrastructure**: No external cron jobs, cloud functions, or separate services
- **Real-time Telemetry**: Every API call is logged with usage metrics and cost calculation
- **Background Monitoring**: Continuous budget checking with configurable breach actions

### Key Components

#### 1. Core Monitoring Service (`core/monitoring.py`)
- Real-time API transaction logging
- Background monitoring loop (5-minute intervals)
- Budget breach detection and action execution
- Dynamic price refreshing (24-hour cycle)
- Firestore integration for data persistence

#### 2. API Client Integration (`services/`)
- **Replicate Client**: Extracts `inference_time_seconds` for cost calculation
- **Gemini Client**: Extracts `promptTokenCount` and `candidatesTokenCount`
- Automatic cost logging for every API call
- Error handling and fallback mechanisms

#### 3. Monitoring API (`api/v1/monitoring.py`)
- REST endpoints for budget management
- Cost summary and status endpoints
- Configuration management API
- Alert testing functionality

#### 4. Web Dashboard (`monitoring_dashboard.html`)
- Real-time cost tracking interface
- Interactive budget configuration
- Visual breach alerts
- API cost breakdown

## 🔧 Technical Implementation

### Cost Calculation
```python
# Replicate/Hugging Face
cost = inference_time_seconds * price_per_second

# Gemini
cost = (input_tokens * input_price) + (output_tokens * output_price)
```

### Budget Breach Actions
- **Log**: Write breach events to application logs
- **Email**: Send alerts to configured email address
- **Disable API**: Automatically disable API calls
- **Slack**: Send notifications to Slack webhook

### Data Storage
- **Firestore Collections**:
  - `api_logs`: Individual API transaction records
  - `configuration/budgets`: Budget settings and pricing

## 📊 New API Endpoints

### Core Processing (Enhanced)
- `POST /process-image` - Now includes cost tracking
- `POST /process-batch` - Now includes cost tracking
- `GET /health` - Enhanced with monitoring status

### Cost Monitoring
- `GET /monitoring/status` - Current monitoring status and spend
- `GET /monitoring/budget` - Get budget configuration
- `PUT /monitoring/budget` - Update budget settings
- `GET /monitoring/costs/{hours}` - Cost summary for time period
- `GET /monitoring/pricing` - Current API pricing
- `POST /monitoring/refresh-pricing` - Manual price refresh
- `POST /monitoring/test-alert` - Test alert functionality

## 🚀 Usage Examples

### API Usage
```python
# Process image with cost tracking
pipeline = EventPosterPipeline()
result = await pipeline.process_image("poster.jpg", user_id="user123")
```

### Budget Configuration
```bash
# Set hourly budget to $2.00
curl -X PUT http://localhost:8000/monitoring/budget \
  -H "Content-Type: application/json" \
  -d '{"hourly_budget_usd": 2.0}'
```

### Dashboard Access
- Open `monitoring_dashboard.html` in browser
- Real-time updates every 30 seconds
- Interactive configuration management

## 📁 Files Added/Modified

### New Files
- `core/monitoring.py` - Core monitoring service
- `services/replicate_client.py` - Replicate API client with monitoring
- `services/gemini_client.py` - Gemini API client with monitoring
- `api/v1/monitoring.py` - Monitoring API endpoints
- `monitoring_dashboard.html` - Web dashboard
- `PR_TEMPLATE.md` - This PR template

### Modified Files
- `pipeline.py` - Integrated with monitoring clients
- `main.py` - Added monitoring startup/shutdown
- `requirements.txt` - Added Firestore dependency
- `README.md` - Updated with monitoring documentation
- `models.py` - Enhanced with monitoring models

## 🔧 Configuration

### Environment Variables
```env
GOOGLE_API_KEY=your_gemini_api_key
REPLICATE_API_TOKEN=your_replicate_token
HUGGINGFACE_API_TOKEN=your_huggingface_token
ALERT_EMAIL=admin@example.com
GOOGLE_APPLICATION_CREDENTIALS=path/to/firestore-credentials.json
```

### Default Settings
- **Hourly Budget**: $1.00
- **Daily Budget**: $10.00
- **Monthly Budget**: $100.00
- **Monitoring Interval**: 5 minutes
- **Price Refresh**: 24 hours

## 🧪 Testing

### Manual Testing
1. Start the application: `uvicorn main:app --reload`
2. Open `monitoring_dashboard.html` in browser
3. Process test images via API
4. Verify cost tracking in dashboard
5. Test budget breach scenarios
6. Verify alert functionality

### API Testing
```bash
# Test monitoring endpoints
curl http://localhost:8000/monitoring/status
curl http://localhost:8000/monitoring/costs/24
curl -X POST http://localhost:8000/monitoring/test-alert
```

## 📈 Benefits

1. **Cost Control**: Prevents runaway costs with automatic monitoring
2. **Zero Infrastructure**: Runs entirely within main application
3. **Real-time Alerts**: Immediate notification of budget breaches
4. **Flexible Actions**: Configurable responses to budget issues
5. **Comprehensive Tracking**: Detailed cost breakdown by API service
6. **Easy Management**: Web dashboard for configuration

## 🔒 Security Considerations

- API keys stored in environment variables
- Firestore credentials properly configured
- No sensitive data logged in transaction records
- Input validation on all monitoring endpoints

## 📝 Documentation

- Updated README with monitoring information
- API documentation available at `/docs`
- Dashboard includes inline help and tooltips
- Code includes comprehensive docstrings

## 🚨 Breaking Changes

- `pipeline.process_image()` is now async and requires `await`
- API clients now require initialization before use
- Firestore credentials must be configured

## 🔄 Migration Guide

### For Existing Users
1. Update environment variables with Firestore credentials
2. Modify code to use `await pipeline.process_image()`
3. Initialize API clients in application startup
4. Configure budget settings via dashboard or API

## ✅ Checklist

- [x] Core monitoring service implemented
- [x] API client integration completed
- [x] Monitoring API endpoints added
- [x] Web dashboard created
- [x] Documentation updated
- [x] Environment variables documented
- [x] Error handling implemented
- [x] Testing procedures documented
- [x] Security considerations addressed
- [x] Migration guide provided

## 🎯 Next Steps

1. **Deploy to staging** for testing
2. **Configure Firestore** credentials
3. **Set up alert email** configuration
4. **Monitor initial usage** and adjust budgets
5. **Train team** on dashboard usage

---

**Reviewers**: Please focus on:
- Cost calculation accuracy
- Error handling robustness
- Security of configuration endpoints
- Performance impact of monitoring
- Usability of dashboard interface
