# Secure Secrets Management System

## Overview

The Event Poster Processing Pipeline implements a robust and secure architecture for managing API keys and other application secrets. This system differentiates between local development and production cloud environments, adhering to the principle of least privilege and preventing secret exposure in source code.

## Core Security Principles

### 1. Zero Hardcoded Secrets ✅

- **No secrets in source code**: API keys and credentials are never written directly into any source code file (`.py`, `.json`, etc.)
- **Environment-based loading**: All secrets are loaded from environment variables or secure secret management services
- **Template-based development**: `.env.example` provides a template without actual secret values

### 2. Environment Parity ✅

- **Abstracted loading**: Application code doesn't need to know how secrets are loaded, only that they are available
- **Unified interface**: Same code works for both local development and production environments
- **Consistent API**: Property accessors provide the same interface regardless of the loading mechanism

### 3. Principle of Least Privilege ✅

- **Minimal permissions**: Production service account has only "Secret Manager Secret Accessor" role
- **Scoped access**: Access is restricted to only the specific secrets the application needs
- **No broad permissions**: No administrative or write permissions granted

### 4. Auditable Access ✅

- **Comprehensive logging**: All secret access attempts are logged
- **Error tracking**: Failed access attempts are logged with details
- **GCP audit trails**: Google Secret Manager provides built-in audit logging

## Architecture

### Directory Structure

```
app/
├── core/
│   ├── config.py                    # Unified configuration management
│   └── clients/
│       └── gcp_secret_manager.py    # Google Secret Manager client
├── main.py                          # Application entry point
└── ...
.env.example                         # Template for developers (no secrets)
.gitignore                          # MUST include .env
```

### Environment Detection

The system automatically detects the environment using the `APP_ENV` environment variable:

- **`APP_ENV=local`**: Load secrets from `.env` file or environment variables
- **`APP_ENV=production`**: Load secrets from Google Secret Manager

## Local Development Setup

### 1. Environment Configuration

```bash
# Copy the template
cp .env.example .env

# Edit .env with your development keys
vim .env
```

### 2. Required Environment Variables

```bash
# Application environment
APP_ENV=local

# API Keys (development values - dual provider architecture)
PORTKEY_API_KEY=your_development_portkey_api_key
HUGGINGFACE_API_TOKEN=your_development_huggingface_token
```

### 3. Usage in Code

```python
from app.core.config import get_settings

# Get settings instance (cached)
settings = get_settings()

# Access secrets securely
portkey_key = settings.portkey_api_key
hf_token = settings.huggingface_api_token

# Check if secret is available
if settings.has_secret('PORTKEY_API_KEY'):
    # Use the secret for LLM gateway
    pass
```

## Production Deployment

### 1. Google Secret Manager Setup

Create secrets in Google Secret Manager using the console or CLI:

```bash
# Create secrets
gcloud secrets create prod-google-api-key --data-file=/path/to/google-key.txt
gcloud secrets create prod-replicate-api-token --data-file=/path/to/replicate-token.txt
gcloud secrets create prod-huggingface-api-token --data-file=/path/to/hf-token.txt
```

### 2. Service Account Configuration

```bash
# Create service account
gcloud iam service-accounts create event-poster-app

# Grant Secret Manager access
gcloud projects add-iam-policy-binding PROJECT_ID \
    --member="serviceAccount:event-poster-app@PROJECT_ID.iam.gserviceaccount.com" \
    --role="roles/secretmanager.secretAccessor"
```

### 3. Environment Variables

```bash
# Production environment
APP_ENV=production
GCP_PROJECT_ID=your-google-cloud-project-id
```

### 4. Secret Naming Convention

Production secrets follow the pattern: `prod-[service]-[key-name]`

- `prod-google-api-key`
- `prod-replicate-api-token`
- `prod-huggingface-api-token`

## Code Examples

### Basic Usage

```python
from app.core.config import get_settings

# Initialize settings (cached)
settings = get_settings()

# Access secrets
portkey_key = settings.portkey_api_key
if portkey_key:
    # Use the API key for LLM gateway
    client = PortkeyClient(api_key=portkey_key)
```

### Backward Compatibility

```python
from app.core.config import Config

# Legacy interface still works
config = Config()
portkey_key = config.PORTKEY_API_KEY
ai_config = config.AI_PROVIDER_CONFIG
```

### Error Handling

```python
from app.core.config import get_settings

try:
    settings = get_settings()
    if not settings.has_secret('PORTKEY_API_KEY'):
        raise ValueError("Portkey API key not configured")

    portkey_key = settings.portkey_api_key
    # Use the LLM gateway API key

except RuntimeError as e:
    logger.error(f"Failed to load configuration: {e}")
    # Handle configuration failure
```

### Configuration Summary

```python
from app.core.config import get_settings

settings = get_settings()
summary = settings.get_config_summary()

print(f"Environment: {summary['environment']}")
print(f"Secrets loaded: {summary['secrets_loaded']}")
print(f"Available secrets: {summary['available_secrets']}")
```

## Security Best Practices

### Development

1. **Never commit .env files**: Ensure `.env` is in `.gitignore`
2. **Use development keys**: Never use production keys in development
3. **Rotate keys regularly**: Change development keys periodically
4. **Limit key permissions**: Use keys with minimal required permissions

### Production

1. **Use dedicated service account**: Create a service account specifically for the application
2. **Minimal IAM permissions**: Grant only "Secret Manager Secret Accessor" role
3. **Regular audits**: Review secret access logs regularly
4. **Key rotation**: Implement regular key rotation policies
5. **Environment isolation**: Keep development and production secrets completely separate

### Monitoring

1. **Access logging**: Monitor secret access patterns
2. **Failed attempts**: Alert on failed secret access attempts
3. **Unusual activity**: Monitor for unusual access patterns
4. **Audit trails**: Regularly review Google Secret Manager audit logs

## Testing

### Unit Tests

```bash
# Run secrets management tests
poetry run python tests/unit/test_secrets_management.py
```

### Integration Tests

```bash
# Run comprehensive demo
poetry run python tests/integration/demo_secrets_system.py
```

### Manual Testing

```bash
# Test local environment
APP_ENV=local PORTKEY_API_KEY=test poetry run python -c "from app.core.config import get_settings; print(get_settings().get_config_summary())"

# Test configuration loading
poetry run python -c "from app.core.config import Config; c = Config(); print('✅ Config loaded')"
```

## Troubleshooting

### Common Issues

#### 1. Missing .env file in development

**Error**: `No .env file found, using environment variables only`

**Solution**: Copy `.env.example` to `.env` and fill in your development keys

#### 2. Production authentication failure

**Error**: `Your default credentials were not found`

**Solutions**:

- Ensure service account is properly configured
- Verify `GOOGLE_APPLICATION_CREDENTIALS` environment variable
- Check that the service account has Secret Manager permissions

#### 3. Missing production secrets

**Error**: `Failed to load critical production secrets`

**Solutions**:

- Verify secrets exist in Google Secret Manager
- Check secret naming convention (`prod-*`)
- Ensure service account has access to the specific secrets

#### 4. Import errors

**Error**: `cannot import name 'secretmanager'`

**Solution**: Install dependencies with `poetry install`

### Debug Mode

Enable debug logging to troubleshoot issues:

```python
import logging
logging.basicConfig(level=logging.DEBUG)

from app.core.config import get_settings
settings = get_settings()
```

## Performance Considerations

### Caching

- **Settings singleton**: Settings are cached using `@lru_cache()` decorator
- **Secret caching**: GCP Secret Manager client caches fetched secrets
- **Performance impact**: Secrets are loaded only once per application lifecycle

### Optimization

- **Lazy loading**: Secrets are loaded only when Settings is first instantiated
- **Batch loading**: Multiple secrets can be fetched efficiently
- **Connection reuse**: GCP client connections are reused

## Compliance and Auditing

### Audit Requirements

1. **Access logging**: All secret access is logged
2. **Error tracking**: Failed access attempts are tracked
3. **Change management**: Secret updates are auditable through GCP
4. **Compliance reporting**: Audit logs can be exported for compliance

### Security Standards

- **OWASP compliance**: Follows OWASP secrets management guidelines
- **Cloud security**: Leverages Google Cloud security best practices
- **Zero trust**: No implicit trust in environment or credentials

## Migration Guide

### From Hardcoded Secrets

1. **Identify hardcoded secrets** in your codebase
2. **Add secrets to .env.example** as templates
3. **Update code** to use `settings.secret_name` instead of hardcoded values
4. **Test locally** with development secrets
5. **Deploy to production** with Google Secret Manager

### From Other Secret Systems

1. **Export existing secrets** to temporary files
2. **Create Google Secret Manager secrets** using the exported values
3. **Update environment variables** (`APP_ENV=production`, `GCP_PROJECT_ID`)
4. **Test the migration** in a staging environment
5. **Deploy to production** and verify functionality

## Support and Maintenance

### Regular Tasks

1. **Secret rotation**: Rotate secrets according to security policies
2. **Access review**: Review who has access to secrets
3. **Audit log review**: Check secret access patterns
4. **Dependency updates**: Keep Google Cloud libraries updated

### Monitoring

1. **Failed access alerts**: Set up alerts for failed secret access
2. **Unusual patterns**: Monitor for unusual access patterns
3. **Performance monitoring**: Track secret loading performance
4. **Error rates**: Monitor configuration loading error rates

---

For additional support or questions about the secrets management system, please refer to the application documentation or contact the development team.
