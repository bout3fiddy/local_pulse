"""
Railway deployment configuration for De Onderbuik v2.
Integrates with existing root-level deployment files.
"""

import os
from pathlib import Path
from typing import Dict, Any, List

from utils.enhanced_logging import get_logger


def generate_railway_config() -> Dict[str, Any]:
    """Generate Railway configuration for De Onderbuik v2."""
    
    config = {
        "build": {
            "builder": "NIXPACKS"
        },
        "deploy": {
            "releaseImage": True,
            "services": [
                {
                    "name": "de-onderbuik-api",
                    "healthcheckPath": "/api/v2/health",
                    "startCommand": "python -m uvicorn api.main:app --host 0.0.0.0 --port $PORT",
                    "variables": {
                        "LOG_LEVEL": "INFO",
                        "LOG_ENVIRONMENT": "production",
                        "LOG_COLORS": "false",
                        "LOG_EMOJIS": "false",
                        "METRICS_PORT": "$PORT"
                    }
                },
                {
                    "name": "telegram-bot",
                    "startCommand": "python -m integrations.telegram --webhook-url $RAILWAY_STATIC_URL/integrations/telegram/webhook",
                    "variables": {
                        "LOG_LEVEL": "INFO",
                        "LOG_ENVIRONMENT": "production"
                    }
                },
                {
                    "name": "monitoring",
                    "startCommand": "python -m monitoring.cli metrics-server --port $PORT",
                    "variables": {
                        "LOG_LEVEL": "INFO",
                        "METRICS_PORT": "$PORT"
                    }
                }
            ]
        }
    }
    
    return config


def get_required_environment_variables() -> List[str]:
    """Get list of required environment variables for deployment."""
    return [
        # Core API keys
        "OPENROUTER_API_KEY",
        "REPLICATE_API_TOKEN", 
        "TAVILY_API_KEY",
        "TELEGRAM_BOT_API_KEY",
        
        # Google Cloud (Firestore)
        "GOOGLE_APPLICATION_CREDENTIALS",
        "GOOGLE_CLOUD_PROJECT",
        
        # Optional
        "SERP_API_KEY",
        
        # Deployment
        "PORT",
        "RAILWAY_STATIC_URL",
        
        # Monitoring
        "LOG_LEVEL",
        "LOG_ENVIRONMENT",
        "COST_ALERT_WEBHOOK_URL"
    ]


def validate_environment() -> Dict[str, Any]:
    """Validate environment variables for deployment."""
    logger = get_logger("deployment_validator")
    
    required_vars = get_required_environment_variables()
    missing_vars = []
    present_vars = []
    
    for var in required_vars:
        if os.getenv(var):
            present_vars.append(var)
        else:
            # Some vars are optional
            if var in ["SERP_API_KEY", "COST_ALERT_WEBHOOK_URL"]:
                continue
            missing_vars.append(var)
    
    validation_result = {
        "valid": len(missing_vars) == 0,
        "missing_variables": missing_vars,
        "present_variables": present_vars,
        "total_required": len(required_vars),
        "total_present": len(present_vars)
    }
    
    logger.log_structured("info", "system_event", {
        "message": "Environment validation completed",
        "valid": validation_result["valid"],
        "missing_count": len(missing_vars),
        "present_count": len(present_vars)
    })
    
    return validation_result


def create_production_startup_script() -> str:
    """Create startup script for production deployment."""
    
    script = """#!/bin/bash
# Production startup script for De Onderbuik v2

set -e

echo "🚀 Starting De Onderbuik v2 production deployment..."

# Validate environment
echo "🔍 Validating environment variables..."
python -c "
from deployment.railway_config import validate_environment
import sys
result = validate_environment()
if not result['valid']:
    print(f'❌ Missing environment variables: {result[\"missing_variables\"]}')
    sys.exit(1)
print('✅ Environment validation passed')
"

# Initialize monitoring
echo "📊 Initializing monitoring system..."
python -c "
from utils.enhanced_logging import configure_global_logging
from utils.cost_tracker import initialize_cost_tracker
from monitoring.metrics import initialize_metrics

logger = configure_global_logging(
    level='INFO',
    environment='production',
    log_dir='/tmp/logs',
    use_colors=False,
    use_emojis=False
)

cost_tracker = initialize_cost_tracker(logger)
metrics = initialize_metrics(logger)

print('✅ Monitoring initialized')
"

# Start the application
echo "🌐 Starting API server..."
exec python -m uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000} --log-level info
"""
    
    return script


def create_dockerfile_for_de_onderbuik_v2() -> str:
    """Create Dockerfile specifically for De Onderbuik v2 (separate from root)."""
    
    dockerfile = """# Dockerfile for De Onderbuik v2
# Optimized for Railway deployment

FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    POETRY_NO_INTERACTION=1 \\
    POETRY_VIRTUALENVS_CREATE=false

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \\
    build-essential \\
    curl \\
    && rm -rf /var/lib/apt/lists/* \\
    && pip install --no-cache-dir poetry

# Set work directory
WORKDIR /app/de_onderbuik_v2

# Copy poetry files
COPY de_onderbuik_v2/pyproject.toml de_onderbuik_v2/poetry.lock ./

# Install dependencies
RUN poetry install --without dev --no-root

# Copy application code
COPY de_onderbuik_v2/ ./

# Copy secrets (if needed)
COPY secrets/ /app/secrets/

# Create non-root user
RUN useradd --create-home --shell /bin/bash app \\
    && chown -R app:app /app
USER app

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \\
    CMD curl -f http://localhost:8000/api/v2/health || exit 1

# Start application
CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
"""
    
    return dockerfile


def update_root_railway_config() -> str:
    """Generate updated railway.toml for root repo that includes De Onderbuik v2."""
    
    config = """[build]
builder = "NIXPACKS"

[deploy]
releaseImage = true

# Original Local Pulse services
[[deploy.services]]
name = "web"
healthcheckPath = "/health"
startCommand = "uvicorn local_pulse.app.main:app --host 0.0.0.0 --port $PORT"

[[deploy.services]]
name = "worker"
startCommand = "celery -A local_pulse.app.worker.celery_app worker --loglevel=info -P solo"

# De Onderbuik v2 services
[[deploy.services]]
name = "de-onderbuik-api"
healthcheckPath = "/api/v2/health"
startCommand = "cd de_onderbuik_v2 && python -m uvicorn api.main:app --host 0.0.0.0 --port $PORT"
[deploy.services.variables]
LOG_LEVEL = "INFO"
LOG_ENVIRONMENT = "production"
LOG_COLORS = "false"
LOG_EMOJIS = "false"

[[deploy.services]]
name = "telegram-bot"
startCommand = "cd de_onderbuik_v2 && python -m integrations.telegram --webhook-url $RAILWAY_STATIC_URL/integrations/telegram/webhook"
[deploy.services.variables]
LOG_LEVEL = "INFO"
LOG_ENVIRONMENT = "production"

[[deploy.services]]
name = "monitoring"
startCommand = "cd de_onderbuik_v2 && python -m monitoring.cli metrics-server --port $PORT"
[deploy.services.variables]
LOG_LEVEL = "INFO"
METRICS_PORT = "$PORT"
"""
    
    return config


if __name__ == "__main__":
    # Generate configs for inspection
    print("🚀 Railway Configuration for De Onderbuik v2")
    print("=" * 50)
    
    # Validate environment
    validation = validate_environment()
    print(f"Environment Valid: {validation['valid']}")
    
    if validation['missing_variables']:
        print(f"Missing Variables: {validation['missing_variables']}")
    
    print(f"Present Variables: {len(validation['present_variables'])}/{validation['total_required']}")
