# Environment Variables Reference

This document provides a comprehensive reference for all environment variables used in Local Pulse.

## Required Variables

### AI Service APIs

#### `OPENROUTER_API_KEY`

- **Type**: String
- **Required**: Yes
- **Description**: API key for OpenRouter multimodal LLM services
- **Format**: `sk-or-v1-[64-character-string]`
- **Example**: `sk-or-v1-1234567890abcdef...`
- **Where to get**: [openrouter.ai](https://openrouter.ai) → API Keys
- **Cost**: ~$0.01-0.05 per poster analysis

#### `REPLICATE_API_KEY`

- **Type**: String
- **Required**: Yes
- **Description**: API key for Replicate poster detection services
- **Format**: `r8_[32-character-string]`
- **Example**: `r8_1234567890abcdef...`
- **Where to get**: [replicate.com](https://replicate.com) → Account → API Tokens
- **Cost**: ~$0.001-0.01 per detection

## WhatsApp Bot Variables

### Twilio Configuration

#### `TWILIO_ACCOUNT_SID`

- **Type**: String
- **Required**: For WhatsApp bot only
- **Description**: Twilio Account SID for WhatsApp integration
- **Format**: `AC[32-character-string]`
- **Example**: `ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`
- **Where to get**: [Twilio Console](https://console.twilio.com) → Dashboard

#### `TWILIO_AUTH_TOKEN`

- **Type**: String
- **Required**: For WhatsApp bot only
- **Description**: Twilio Auth Token for API authentication
- **Format**: `[32-character-string]`
- **Example**: `your-32-character-auth-token`
- **Where to get**: [Twilio Console](https://console.twilio.com) → Dashboard
- **Security**: Keep secret, rotate regularly

### Google Cloud Platform

#### `GCP_PROJECT_ID`

- **Type**: String
- **Required**: For cloud storage and database
- **Description**: Google Cloud Project ID
- **Format**: `[project-name]` or `[project-name-123456]`
- **Example**: `local-pulse-production`
- **Where to get**: [GCP Console](https://console.cloud.google.com) → Project Info

#### `GCS_BUCKET_NAME`

- **Type**: String
- **Required**: For image storage
- **Description**: Google Cloud Storage bucket name for image storage
- **Format**: `[globally-unique-bucket-name]`
- **Example**: `local-pulse-images-prod`
- **Where to get**: Create in [GCP Console](https://console.cloud.google.com) → Storage

#### `GOOGLE_APPLICATION_CREDENTIALS`

- **Type**: File Path
- **Required**: For local development with GCP
- **Description**: Path to GCP service account JSON key file
- **Format**: `/path/to/service-account.json`
- **Example**: `/home/user/.config/gcp/service-account.json`
- **Where to get**: GCP Console → IAM → Service Accounts → Create Key

#### `GOOGLE_APPLICATION_CREDENTIALS_JSON`

- **Type**: JSON String
- **Required**: For Railway deployment with GCP
- **Description**: Complete service account JSON as string (Railway-specific)
- **Format**: `{"type":"service_account","project_id":"...","private_key":"..."}`
- **Example**: See GCP service account JSON file content
- **Usage**: Railway environment variables only

## Optional Configuration

### Application Settings

#### `LOG_LEVEL`

- **Type**: String
- **Required**: No
- **Default**: `INFO`
- **Description**: Logging level for application output
- **Valid values**: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`
- **Example**: `DEBUG`
- **Usage**: Set to `DEBUG` for detailed troubleshooting

#### `FIRESTORE_COLLECTION`

- **Type**: String
- **Required**: No
- **Default**: `events`
- **Description**: Firestore collection name for storing event data
- **Format**: `[collection-name]`
- **Example**: `events_prod` or `events_dev`
- **Usage**: Separate collections for different environments

### Processing Configuration

#### `CONFIDENCE_THRESHOLD`

- **Type**: Float
- **Required**: No
- **Default**: `0.5`
- **Description**: Minimum confidence threshold for poster detection
- **Range**: `0.0` to `1.0`
- **Example**: `0.6`
- **Usage**: Higher values = fewer but more accurate detections

#### `MAX_TOKENS`

- **Type**: Integer
- **Required**: No
- **Default**: `3000`
- **Description**: Maximum tokens for LLM response generation
- **Range**: `100` to `8000`
- **Example**: `4000`
- **Usage**: Higher values = more detailed analysis but higher cost

#### `TEMPERATURE`

- **Type**: Float
- **Required**: No
- **Default**: `0.1`
- **Description**: LLM creativity/randomness level
- **Range**: `0.0` to `1.0`
- **Example**: `0.2`
- **Usage**: Lower values = more deterministic responses

### Model Configuration

#### `OPENROUTER_MODEL`

- **Type**: String
- **Required**: No
- **Default**: `google/gemini-2.5-flash-lite`
- **Description**: OpenRouter model identifier for LLM analysis
- **Valid values**:
  - `google/gemini-2.5-flash-lite` (fastest, cheapest)
  - `google/gemini-2.0-flash-exp:free` (free tier)
  - `anthropic/claude-3.5-sonnet` (highest quality)
  - `openai/gpt-4o` (OpenAI's latest)
- **Example**: `anthropic/claude-3.5-sonnet`

#### `REPLICATE_MODEL`

- **Type**: String
- **Required**: No
- **Default**: `adirik/grounding-dino:efd10a8ddc57ea28773327e881ce95e20cc1d734c589f7dd01d2036921ed78aa`
- **Description**: Replicate model identifier for poster detection
- **Format**: `[username]/[model-name]:[version-hash]`
- **Example**: `adirik/grounding-dino:latest`

### Development Settings

#### `ENABLE_MOCKING`

- **Type**: Boolean
- **Required**: No
- **Default**: `false`
- **Description**: Enable API mocking for testing
- **Valid values**: `true`, `false`, `1`, `0`
- **Example**: `true`
- **Usage**: Testing without API calls

#### `NGROK_DOMAIN`

- **Type**: String
- **Required**: For local WhatsApp development
- **Description**: Static ngrok domain for consistent webhook URLs
- **Format**: `[subdomain].ngrok-free.app`
- **Example**: `local-pulse-dev.ngrok-free.app`
- **Where to get**: [ngrok Dashboard](https://dashboard.ngrok.com) → Domains

## Platform-Specific Variables

### Railway Deployment

#### `PORT`

- **Type**: Integer
- **Required**: Railway auto-sets this
- **Description**: Port for the web application
- **Default**: Set by Railway platform
- **Example**: `8000`
- **Usage**: Automatically configured by Railway

#### `RAILWAY_ENVIRONMENT`

- **Type**: String
- **Required**: Railway auto-sets this
- **Description**: Railway environment identifier
- **Values**: `production`, `staging`
- **Usage**: Automatically set by Railway

### Docker Environment

#### `PYTHONPATH`

- **Type**: String
- **Required**: Sometimes needed in Docker
- **Description**: Python module search path
- **Default**: `/app`
- **Example**: `/app:/app/local_pulse`
- **Usage**: Ensure imports work correctly in containers

## Environment File Templates

### `.env.example` (Development)

```bash
# Required API Keys
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key-here
REPLICATE_API_KEY=r8_your-replicate-key-here

# WhatsApp Bot (Optional)
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your-twilio-auth-token

# Google Cloud Platform (Optional)
GCP_PROJECT_ID=your-gcp-project
GCS_BUCKET_NAME=your-gcs-bucket
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# Configuration (Optional)
LOG_LEVEL=INFO
FIRESTORE_COLLECTION=events
CONFIDENCE_THRESHOLD=0.5
MAX_TOKENS=3000
TEMPERATURE=0.1

# Development (Optional)
NGROK_DOMAIN=your-domain.ngrok-free.app
ENABLE_MOCKING=false
```

### `.env.production` (Production)

```bash
# Required API Keys
OPENROUTER_API_KEY=sk-or-v1-production-key
REPLICATE_API_KEY=r8_production-key

# WhatsApp Bot
TWILIO_ACCOUNT_SID=AC_production_sid
TWILIO_AUTH_TOKEN=production_auth_token

# Google Cloud Platform
GCP_PROJECT_ID=local-pulse-prod
GCS_BUCKET_NAME=local-pulse-images-prod
FIRESTORE_COLLECTION=events

# Production Configuration
LOG_LEVEL=INFO
CONFIDENCE_THRESHOLD=0.6
MAX_TOKENS=3000
TEMPERATURE=0.1
OPENROUTER_MODEL=anthropic/claude-3.5-sonnet
```

### `.env.test` (Testing)

```bash
# Test API Keys (use separate keys or mocking)
OPENROUTER_API_KEY=test-key
REPLICATE_API_KEY=test-key
ENABLE_MOCKING=true

# Test Database
GCP_PROJECT_ID=local-pulse-test
FIRESTORE_COLLECTION=events_test

# Test Configuration
LOG_LEVEL=DEBUG
CONFIDENCE_THRESHOLD=0.3
MAX_TOKENS=1000
```

## Loading Environment Variables

### Python Code

```python
import os
from dotenv import load_dotenv

# Load from .env file
load_dotenv()

# Load from specific file
load_dotenv('.env.production')

# Access variables
api_key = os.getenv('OPENROUTER_API_KEY')
log_level = os.getenv('LOG_LEVEL', 'INFO')  # With default

# Type conversion
max_tokens = int(os.getenv('MAX_TOKENS', '3000'))
confidence = float(os.getenv('CONFIDENCE_THRESHOLD', '0.5'))
enable_debug = os.getenv('LOG_LEVEL') == 'DEBUG'
```

### Shell Scripts

```bash
# Load from .env file
set -a  # automatically export all variables
source .env
set +a

# Or load specific file
source .env.production

# Check if variable is set
if [ -z "$OPENROUTER_API_KEY" ]; then
    echo "Error: OPENROUTER_API_KEY not set"
    exit 1
fi
```

### Docker

```dockerfile
# Load from .env file
ENV_FILE .env

# Or set directly
ENV OPENROUTER_API_KEY=sk-or-v1-...
ENV LOG_LEVEL=INFO
```

## Security Best Practices

### API Key Security

1. **Never commit API keys** to version control
2. **Use different keys** for development/production
3. **Rotate keys regularly** (monthly recommended)
4. **Monitor API usage** for unusual activity
5. **Use environment-specific keys** when possible

### File Permissions

```bash
# Secure .env files
chmod 600 .env .env.production

# Secure service account files
chmod 600 /path/to/service-account.json
```

### Environment Separation

```bash
# Different .env files for different environments
.env.development
.env.staging
.env.production
.env.test

# Load appropriate file based on environment
ENV=$(NODE_ENV:-development)
load_dotenv(".env.$ENV")
```

## Validation and Troubleshooting

### Validation Script

```python
#!/usr/bin/env python3
"""Validate environment configuration."""

import os
import sys
from dotenv import load_dotenv

def validate_env():
    load_dotenv()

    # Required variables
    required = [
        'OPENROUTER_API_KEY',
        'REPLICATE_API_KEY'
    ]

    # Optional but recommended for WhatsApp bot
    whatsapp_vars = [
        'TWILIO_ACCOUNT_SID',
        'TWILIO_AUTH_TOKEN',
        'GCP_PROJECT_ID'
    ]

    errors = []
    warnings = []

    # Check required variables
    for var in required:
        value = os.getenv(var)
        if not value:
            errors.append(f"Missing required variable: {var}")
        elif var == 'OPENROUTER_API_KEY' and not value.startswith('sk-or-v1-'):
            errors.append(f"Invalid format for {var} (should start with 'sk-or-v1-')")
        elif var == 'REPLICATE_API_KEY' and not value.startswith('r8_'):
            errors.append(f"Invalid format for {var} (should start with 'r8_')")

    # Check WhatsApp variables
    for var in whatsapp_vars:
        if not os.getenv(var):
            warnings.append(f"WhatsApp bot variable not set: {var}")

    # Check numeric variables
    numeric_vars = {
        'CONFIDENCE_THRESHOLD': (0.0, 1.0),
        'MAX_TOKENS': (100, 8000),
        'TEMPERATURE': (0.0, 1.0)
    }

    for var, (min_val, max_val) in numeric_vars.items():
        value = os.getenv(var)
        if value:
            try:
                num_val = float(value)
                if not min_val <= num_val <= max_val:
                    warnings.append(f"{var}={value} outside recommended range [{min_val}, {max_val}]")
            except ValueError:
                errors.append(f"Invalid numeric value for {var}: {value}")

    # Print results
    if errors:
        print("❌ Configuration Errors:")
        for error in errors:
            print(f"  - {error}")

    if warnings:
        print("⚠️ Configuration Warnings:")
        for warning in warnings:
            print(f"  - {warning}")

    if not errors and not warnings:
        print("✅ Environment configuration is valid!")

    return len(errors) == 0

if __name__ == "__main__":
    if not validate_env():
        sys.exit(1)
```

### Common Issues

**Issue**: Variables not loading

```bash
# Check .env file exists and is readable
ls -la .env

# Check file has no syntax errors
cat .env | grep -E '^[A-Z_]+=.*$'

# Verify loading in Python
python -c "
from dotenv import load_dotenv
import os
load_dotenv()
print('Loaded vars:', [k for k in os.environ.keys() if k.startswith(('OPENROUTER', 'REPLICATE'))])
"
```

**Issue**: Railway deployment variables not working

```bash
# Check Railway environment variables
railway variables

# Set variables in Railway
railway variables set OPENROUTER_API_KEY=sk-or-v1-...

# For GCP JSON, use the special variable
railway variables set GOOGLE_APPLICATION_CREDENTIALS_JSON='{"type":"service_account",...}'
```
