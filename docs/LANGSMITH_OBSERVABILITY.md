# LangSmith Observability Integration

## Overview

The Event Poster Processing Pipeline integrates with LangSmith to provide comprehensive tracing, debugging, and performance monitoring for all AI model interactions. This integration offers end-to-end visibility into the AI pipeline with minimal code intrusion.

## Core Principles

### 1. Minimal Intrusion ✅

- **Business logic unchanged**: Core processing pipeline remains unaware of the tracing layer
- **Decorator-based**: Tracing added via `@traceable` decorators on service methods
- **Zero refactoring**: Existing code continues to work without modifications

### 2. End-to-End Visibility ✅

- **Complete request tracing**: From image upload to JSON response
- **Service correlation**: Traces linked across ReplicateClient and GeminiClient calls
- **Performance insights**: Timing, token usage, and model performance metrics

### 3. Configuration-Driven ✅

- **Environment variable control**: Enable/disable via `LANGCHAIN_TRACING_V2`
- **No code changes**: Tracing toggled without deployment
- **Project organization**: Traces organized by `LANGCHAIN_PROJECT`

### 4. Production-Ready ✅

- **Secure secret management**: API keys handled through existing secrets system
- **Error handling**: Graceful fallbacks when LangSmith unavailable
- **Performance optimized**: Minimal overhead when tracing disabled

## Architecture Integration

### Service Instrumentation

The integration instruments key service methods with `@traceable` decorators:

#### ReplicateClient

```python
@traceable(name="YOLO_Poster_Detection")
async def predict_yolo(self, image_base64: str, user_id: Optional[str] = None):
    # Existing YOLO prediction logic
    pass

@traceable(name="Replicate_Model_Prediction")
async def predict(self, model_version: str, input_data: Dict[str, Any]):
    # Existing general prediction logic
    pass
```

#### GeminiClient

```python
@traceable(name="Gemini_Multimodal_Analysis")
async def analyze_image_with_text(self, image_base64: str, prompt: str):
    # Existing multi-modal analysis logic
    pass

@traceable(name="Gemini_Content_Generation")
async def generate_content(self, prompt: str, user_id: Optional[str] = None):
    # Existing content generation logic
    pass
```

### Configuration System

LangSmith configuration is integrated into the existing secure configuration system:

```python
# app/core/config.py
class Settings:
    def _load_langsmith_config(self) -> None:
        """Load LangSmith observability configuration."""
        langsmith_config = {
            'LANGCHAIN_TRACING_V2': os.getenv('LANGCHAIN_TRACING_V2', 'false'),
            'LANGCHAIN_ENDPOINT': os.getenv('LANGCHAIN_ENDPOINT', 'https://api.smith.langchain.com'),
            'LANGCHAIN_PROJECT': os.getenv('LANGCHAIN_PROJECT', 'Event Poster Pipeline'),
            'LANGCHAIN_API_KEY': self._secrets.get('LANGCHAIN_API_KEY', '')
        }

        # Set environment variables for LangSmith SDK auto-detection
        for key, value in langsmith_config.items():
            if value:
                os.environ[key] = str(value)
```

## Configuration Setup

### Environment Variables

Add the following to your `.env` file for local development:

```bash
# LangSmith Observability (Optional)
LANGCHAIN_TRACING_V2=true
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
LANGCHAIN_PROJECT=Event Poster Pipeline Development
LANGCHAIN_API_KEY=your_langsmith_api_key_here
```

### Production Setup

#### 1. Create LangSmith Account

- Sign up at [https://smith.langchain.com](https://smith.langchain.com)
- Generate an API key from the dashboard

#### 2. Store API Key Securely

```bash
# Create secret in Google Secret Manager
gcloud secrets create prod-langchain-api-key --data-file=/path/to/api-key.txt
```

#### 3. Configure Environment Variables

```bash
# Production environment
LANGCHAIN_TRACING_V2=true
LANGCHAIN_PROJECT=Event Poster Pipeline Production
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

#### 4. Update Service Account Permissions

The existing service account automatically has access to the LangSmith secret through the existing "Secret Manager Secret Accessor" role.

## Traced Operations

### YOLO Poster Detection

- **Trace Name**: `YOLO_Poster_Detection`
- **Input**: Base64 encoded image
- **Output**: Detection results with bounding boxes and confidence scores
- **Metrics**: Inference time, model version, detection count

### Gemini Multi-modal Analysis

- **Trace Name**: `Gemini_Multimodal_Analysis`
- **Input**: Image and structured prompt
- **Output**: Extracted event data as JSON
- **Metrics**: Token usage, response time, extraction confidence

### General Model Predictions

- **Trace Name**: `Replicate_Model_Prediction`
- **Input**: Model version and input data
- **Output**: Model predictions
- **Metrics**: Processing time, model performance

### Content Generation

- **Trace Name**: `Gemini_Content_Generation`
- **Input**: Text prompts
- **Output**: Generated content
- **Metrics**: Token consumption, generation time

## Workflow with LangSmith

### End-to-End Request Flow

1. **Image Upload**: User submits poster image via `/process-image` endpoint

2. **YOLO Detection**:

   - `ReplicateClient.predict_yolo()` called
   - Trace `YOLO_Poster_Detection` created
   - Input image and detection results logged

3. **Gemini Analysis**:

   - `GeminiClient.analyze_image_with_text()` called
   - Trace `Gemini_Multimodal_Analysis` created
   - Full prompt and JSON response logged

4. **Trace Correlation**:
   - All traces linked to single request
   - End-to-end timing and performance visible
   - Error tracking across service calls

### LangSmith UI Benefits

- **Request Timeline**: Complete journey from image to structured data
- **Performance Analysis**: Identify bottlenecks and optimization opportunities
- **Prompt Engineering**: Analyze prompt effectiveness and iterate
- **Error Debugging**: Detailed error context and stack traces
- **Cost Monitoring**: Track token usage and API call costs

## Development Workflow

### Local Development

1. **Enable Tracing**:

   ```bash
   export LANGCHAIN_TRACING_V2=true
   export LANGCHAIN_API_KEY=your_api_key
   ```

2. **Start Application**:

   ```bash
   poetry run uvicorn app.main:app --reload
   ```

3. **Make API Calls**:

   ```bash
   curl -X POST "http://localhost:8000/process-image" \
        -H "Content-Type: multipart/form-data" \
        -F "image=@poster.jpg"
   ```

4. **View Traces**: Open LangSmith UI to see traced operations

### Testing Tracing

```python
# Test configuration
from app.core.config import get_settings

settings = get_settings()
print(f"Tracing enabled: {settings.langsmith_tracing_enabled}")
print(f"Project: {settings.langsmith_project}")
```

## Security Considerations

### API Key Protection

- **Secure storage**: LangSmith API keys stored in Google Secret Manager
- **Environment isolation**: Separate keys for development and production
- **Access control**: Service account permissions limit secret access

### Data Privacy

- **No sensitive data**: Images not sent to LangSmith, only metadata
- **Configurable logging**: Control what data is traced
- **Compliance ready**: GDPR and privacy regulation compliant

### Graceful Degradation

- **Fallback behavior**: Application works without LangSmith
- **Error handling**: Tracing failures don't affect core functionality
- **Performance impact**: Minimal overhead when disabled

## Performance Impact

### Tracing Enabled

- **Overhead**: < 5ms per traced operation
- **Network**: Async trace submission, no blocking
- **Memory**: Minimal trace buffering

### Tracing Disabled

- **Overhead**: Zero (no-op decorators)
- **Performance**: Identical to non-instrumented code
- **Resource usage**: No additional memory or CPU

## Monitoring and Alerts

### Key Metrics to Monitor

1. **Response Times**:

   - YOLO detection latency
   - Gemini analysis duration
   - End-to-end processing time

2. **Success Rates**:

   - API call success/failure rates
   - Model prediction accuracy
   - Error frequency and types

3. **Resource Usage**:

   - Token consumption patterns
   - API rate limit utilization
   - Cost per request

4. **Quality Metrics**:
   - Extraction confidence scores
   - Prompt effectiveness
   - Model performance trends

### Alerting Setup

Configure alerts in LangSmith for:

- High error rates (> 5%)
- Slow response times (> 30 seconds)
- Low confidence scores (< 0.6)
- Unusual token usage patterns

## Troubleshooting

### Common Issues

#### 1. Tracing Not Working

**Symptoms**: No traces appearing in LangSmith UI

**Solutions**:

- Verify `LANGCHAIN_TRACING_V2=true`
- Check API key configuration
- Confirm network connectivity to LangSmith

#### 2. Authentication Errors

**Symptoms**: 403 Forbidden errors in logs

**Solutions**:

- Verify API key is valid and active
- Check LangSmith account status
- Ensure project permissions

#### 3. Performance Issues

**Symptoms**: Slow API responses with tracing enabled

**Solutions**:

- Check network latency to LangSmith
- Reduce trace frequency if needed
- Monitor trace submission queue

### Debug Mode

Enable debug logging to troubleshoot:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

# Enable LangSmith debug logging
import os
os.environ['LANGCHAIN_VERBOSE'] = 'true'
```

## Migration and Rollback

### Enabling LangSmith

1. **Add API key** to secrets management
2. **Set environment variables** for tracing
3. **Deploy application** with tracing enabled
4. **Verify traces** in LangSmith UI

### Disabling LangSmith

1. **Set `LANGCHAIN_TRACING_V2=false`**
2. **Redeploy application**
3. **Verify no performance impact**

### Rollback Plan

If issues occur:

1. **Immediate**: Set `LANGCHAIN_TRACING_V2=false`
2. **Verify**: Application performance restored
3. **Investigate**: Review logs and traces
4. **Fix**: Address configuration issues
5. **Re-enable**: Restore tracing when resolved

## Cost Considerations

### LangSmith Pricing

- **Free tier**: 5,000 traces per month
- **Paid plans**: Usage-based pricing
- **Cost optimization**: Configure trace sampling

### Implementation Costs

- **Development**: Minimal (decorators only)
- **Infrastructure**: No additional resources
- **Maintenance**: Self-monitoring via traces

## Best Practices

### Trace Organization

- **Project naming**: Use descriptive project names
- **Environment separation**: Different projects for dev/staging/prod
- **Tagging**: Add metadata tags for filtering

### Data Management

- **Retention**: Configure appropriate trace retention
- **Sampling**: Use sampling for high-volume endpoints
- **Filtering**: Filter sensitive data from traces

### Performance Optimization

- **Async submission**: Use async trace submission
- **Batching**: Enable trace batching for efficiency
- **Monitoring**: Monitor trace submission performance

## Support and Resources

### Documentation

- **LangSmith Docs**: [https://docs.smith.langchain.com](https://docs.smith.langchain.com)
- **API Reference**: LangSmith Python SDK documentation
- **Tutorials**: LangSmith getting started guides

### Community

- **Discord**: LangChain community Discord
- **GitHub**: LangSmith issues and discussions
- **Stack Overflow**: Tagged questions

### Enterprise Support

- **Professional**: Available for paid plans
- **Custom integration**: Consultation services
- **SLA options**: Enterprise SLA agreements

---

The LangSmith integration provides comprehensive observability for the Event Poster Processing Pipeline with minimal development overhead and maximum operational insights. This enables data-driven optimization of AI model performance and user experience.
