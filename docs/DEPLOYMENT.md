# Deployment Guide

This guide covers how to deploy the Event Poster Processing Pipeline in various environments.

## Prerequisites

- Python 3.8 or higher
- Docker (for containerized deployment)
- API keys for external services

## Quick Start

### 1. Local Development Setup

```bash
# Clone the repository
git clone <repository-url>
cd event-poster-pipeline

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env with your API keys

# Run the application
uvicorn main:app --reload
```

### 2. Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up --build

# Or build and run manually
docker build -t event-poster-api .
docker run -p 8000:8000 --env-file .env event-poster-api
```

### 3. Production Deployment

#### Using Docker Compose (Recommended)

```bash
# Production deployment
docker-compose -f docker-compose.yml up -d

# Check logs
docker-compose logs -f event-poster-api

# Scale if needed
docker-compose up -d --scale event-poster-api=3
```

#### Using Kubernetes

```bash
# Apply Kubernetes manifests
kubectl apply -f k8s/

# Check deployment status
kubectl get pods
kubectl get services
```

## API Keys Setup

### 1. Google Gemini API

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Add to your `.env` file:
   ```
   GOOGLE_API_KEY=your_api_key_here
   ```

### 2. Replicate API

1. Go to [Replicate](https://replicate.com/account/api-tokens)
2. Create a new API token
3. Add to your `.env` file:
   ```
   REPLICATE_API_TOKEN=your_token_here
   ```

### 3. Hugging Face API (Alternative)

1. Go to [Hugging Face](https://huggingface.co/settings/tokens)
2. Create a new access token
3. Add to your `.env` file:
   ```
   HUGGINGFACE_API_TOKEN=your_token_here
   ```

## Configuration

### Environment Variables

| Variable | Required | Description | Default |
|----------|----------|-------------|---------|
| `GOOGLE_API_KEY` | Yes | Google Gemini API key | - |
| `REPLICATE_API_TOKEN` | Yes | Replicate API token | - |
| `HUGGINGFACE_API_TOKEN` | No | Hugging Face API token | - |
| `LOG_LEVEL` | No | Logging level | INFO |
| `SECRET_KEY` | No | Application secret key | auto-generated |

### Model Configuration

The pipeline supports multiple model providers. Configure in `config.py`:

```python
# Use Replicate (default)
YOLO_PROVIDER = 'replicate'
TROCR_PROVIDER = 'replicate'

# Or use Hugging Face
YOLO_PROVIDER = 'huggingface'
TROCR_PROVIDER = 'huggingface'
```

## Testing

### 1. Health Check

```bash
curl http://localhost:8000/health
```

### 2. Process Single Image

```bash
curl -X POST "http://localhost:8000/process-image" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@path/to/your/image.jpg"
```

### 3. Web Interface

1. Open `web_interface.html` in your browser
2. Upload an image and test the API

### 4. Python Script

```bash
python test_pipeline.py path/to/image.jpg
```

## Monitoring

### Health Checks

The application includes built-in health checks:

- **Endpoint**: `/health`
- **Docker**: `HEALTHCHECK` directive
- **Kubernetes**: Liveness and readiness probes

### Logging

Logs are available via:

```bash
# Docker
docker-compose logs -f event-poster-api

# Kubernetes
kubectl logs -f deployment/event-poster-api
```

### Metrics

Monitor API usage and performance:

- Request count and response times
- Error rates
- Model inference times
- Memory and CPU usage

## Troubleshooting

### Common Issues

#### 1. API Key Errors

**Symptoms**: 401/403 errors from external APIs

**Solutions**:
- Verify API keys are correct
- Check API key permissions
- Ensure environment variables are set

#### 2. Model Loading Failures

**Symptoms**: Timeout or connection errors

**Solutions**:
- Check internet connectivity
- Verify model endpoints are accessible
- Try alternative model providers

#### 3. Memory Issues

**Symptoms**: Out of memory errors

**Solutions**:
- Reduce `MAX_IMAGE_SIZE` in config
- Increase container memory limits
- Process images in smaller batches

#### 4. Performance Issues

**Symptoms**: Slow processing times

**Solutions**:
- Enable image caching
- Use GPU acceleration if available
- Optimize image preprocessing

### Debug Mode

Enable debug logging:

```bash
export LOG_LEVEL=DEBUG
```

Or in Docker:

```yaml
environment:
  - LOG_LEVEL=DEBUG
```

## Security Considerations

### 1. API Security

- Use HTTPS in production
- Implement rate limiting
- Add authentication if needed
- Validate file uploads

### 2. Data Privacy

- Don't log sensitive image data
- Implement data retention policies
- Use secure storage for uploaded files

### 3. Network Security

- Restrict API access to trusted sources
- Use VPN for internal deployments
- Monitor for suspicious activity

## Scaling

### Horizontal Scaling

```bash
# Scale with Docker Compose
docker-compose up -d --scale event-poster-api=3

# Scale with Kubernetes
kubectl scale deployment event-poster-api --replicas=5
```

### Load Balancing

Use a reverse proxy (nginx, traefik) for load balancing:

```nginx
upstream event_poster_api {
    server localhost:8000;
    server localhost:8001;
    server localhost:8002;
}

server {
    listen 80;
    location / {
        proxy_pass http://event_poster_api;
    }
}
```

### Caching

Implement caching for improved performance:

```python
# Redis caching example
import redis
from functools import wraps

redis_client = redis.Redis.from_url(os.getenv('REDIS_URL'))

def cache_result(ttl=3600):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            cache_key = f"{func.__name__}:{hash(str(args) + str(kwargs))}"
            result = redis_client.get(cache_key)
            if result:
                return json.loads(result)
            result = func(*args, **kwargs)
            redis_client.setex(cache_key, ttl, json.dumps(result))
            return result
        return wrapper
    return decorator
```

## Backup and Recovery

### Data Backup

```bash
# Backup uploaded files
tar -czf uploads_backup.tar.gz uploads/

# Backup configuration
cp .env .env.backup
```

### Disaster Recovery

1. Restore from backups
2. Redeploy containers
3. Verify health checks
4. Test API functionality

## Support

For issues and questions:

1. Check the troubleshooting section
2. Review application logs
3. Test with sample images
4. Contact support team

## License

This project is licensed under the MIT License - see the LICENSE file for details.