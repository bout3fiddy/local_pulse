# Phase 8: Deployment — Code Directives (Revised)

## Objective

Deploy the complete De Onderbuik v3 system to Railway with simplified service architecture, hardened production configurations, and comprehensive external service provisioning.

## Critical Decisions & Rationale

### 1. Railway Service Architecture (Simplified)

**Directive**: Deploy as two separate Railway services with shared environment variables - a unified app service and a dedicated worker service.

```toml
# railway.toml - Root configuration
[build]
builder = "NIXPACKS"
buildCommand = "poetry install --only main && make collect-static"

[deploy]
startCommand = "make start-production"
healthcheckPath = "/health"
healthcheckTimeout = 30
restartPolicyType = "ON_FAILURE"
restartPolicyMaxRetries = 3

# Service-specific configs in separate files
```

```python
# infra/railway/services.py
class RailwayServices:
    """Define Railway service configurations."""

    SERVICES = {
        "app": {
            "name": "deonderbuik-app",
            "port": 8000,
            "start_command": "uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4",
            "health_check": "/health",
            "domains": ["deonderbuik.nl", "www.deonderbuik.nl", "api.deonderbuik.nl"],
            "replicas": 3,
            "cpu": 1,
            "memory": 1024,
            "description": "Unified web UI and API service"
        },
        "worker": {
            "name": "deonderbuik-worker",
            "port": 8001,
            "start_command": "python -m workers.enrichment.worker",
            "health_check": "/worker/health",
            "domains": [],  # No public access
            "replicas": 2,
            "cpu": 1,
            "memory": 1024,
            "description": "Asynchronous enrichment worker"
        }
    }

    @classmethod
    def generate_configs(cls):
        """Generate Railway service configurations."""

        for service_name, config in cls.SERVICES.items():
            # Generate railway.toml for each service
            toml_content = f"""
[build]
builder = "NIXPACKS"
buildCommand = "poetry install --only main && make collect-static"

[deploy]
startCommand = "{config['start_command']}"
healthcheckPath = "{config['health_check']}"
healthcheckTimeout = 30
restartPolicyType = "ON_FAILURE"
numReplicas = {config['replicas']}

[resources]
cpu = {config['cpu']}
memory = {config['memory']}

[staticFiles]
path = "/static"
directory = "collected_static"
"""

            with open(f"railway-{service_name}.toml", "w") as f:
                f.write(toml_content)
```

**Why Two Services**:

- Simplified architecture reduces complexity
- Lower internal network latency for UI-API communication
- Unified scaling for web and API endpoints
- Worker isolation for CPU-intensive tasks
- Easier deployment and monitoring

**Alternatives Considered**:

- Three services: Unnecessary complexity for MVP
- Monolithic: Less flexible scaling for workers
- Serverless: Cold start issues

**Recommendation**: Two-service model balances simplicity with scalability.

### 2. Environment Configuration (Production-Hardened)

**Directive**: Use Railway's shared environment variables with production-grade models and service-specific overrides.

```python
# infra/railway/env_config.py
class EnvironmentConfig:
    """Manage environment variables for Railway deployment."""

    # Shared across all services
    SHARED_VARS = {
        # API Keys (stored in Railway secrets)
        "OPENROUTER_API_KEY": "${OPENROUTER_API_KEY}",
        "TAVILY_API_KEY": "${TAVILY_API_KEY}",
        "PINECONE_API_KEY": "${PINECONE_API_KEY}",
        "GCP_SERVICE_ACCOUNT_KEY": "${GCP_SERVICE_ACCOUNT_KEY}",

        # Service URLs (Railway internal networking)
        "REDIS_URL": "${REDIS_URL}",
        "DATABASE_URL": "${DATABASE_URL}",

        # Configuration
        "ENVIRONMENT": "production",
        "LOG_LEVEL": "INFO",
        "ENABLE_ENRICHMENT": "true",
        "ENABLE_CACHING": "true",

        # Vector DB
        "PINECONE_INDEX": "deonderbuik-prod",
        "PINECONE_ENVIRONMENT": "us-east-1",

        # Models - PRODUCTION ONLY (no experimental/free models)
        # Note: Model configuration is centralized in settings.py

        # GCP Configuration
        "GCP_PROJECT_ID": "deonderbuik-prod",
        "FIRESTORE_DATABASE": "(default)",
        "CLOUD_TASKS_QUEUE": "enrichment-prod",
        "CLOUD_TASKS_LOCATION": "europe-west1"
    }

    # Service-specific overrides
    SERVICE_VARS = {
        "app": {
            "PORT": "8000",
            "WORKERS": "4",
            "SESSION_SECRET": "${SESSION_SECRET}",
            "CORS_ORIGINS": "https://deonderbuik.nl,https://www.deonderbuik.nl",
            "MAX_UPLOAD_SIZE": "10485760",  # 10MB
            "RATE_LIMIT_PER_MINUTE": "60",
            "STATIC_URL": "https://cdn.railway.app/static/"
        },
        "worker": {
            "PORT": "8001",
            "WORKERS": "2",
            "JOB_BATCH_SIZE": "10",
            "ENRICHMENT_DELAY_SECONDS": "30",
            "MAX_RETRIES": "3",
            "RETRY_DELAY": "60"
        }
    }

    @classmethod
    def validate_production_config(cls):
        """Validate production configuration."""

        # CRITICAL: Ensure no experimental/free models in production
        # Model validation is handled in ai/config/models.py

        return True

    @classmethod
    def generate_env_file(cls, service: str, environment: str = "production"):
        """Generate .env file for specific service."""

        # Validate production config
        if environment == "production":
            cls.validate_production_config()

        env_vars = {**cls.SHARED_VARS}

        # Add service-specific vars
        if service in cls.SERVICE_VARS:
            env_vars.update(cls.SERVICE_VARS[service])

        # Add environment-specific overrides
        if environment == "staging":
            env_vars.update({
                "ENVIRONMENT": "staging",
                "LOG_LEVEL": "DEBUG",
                "PINECONE_INDEX": "deonderbuik-staging",
                "GCP_PROJECT_ID": "deonderbuik-staging",
                "CLOUD_TASKS_QUEUE": "enrichment-staging",
                # Staging can use experimental models for testing
                # Model configuration handled in ai/config/models.py
            })

        return "\n".join([f"{k}={v}" for k, v in env_vars.items()])
```

**Important Note on Production Models**:
Production environments MUST use stable, non-experimental LLM models. Free or experimental models (containing "free", "exp", or "experimental" in their names) are unsuitable for production due to:

- Potential instability and breaking changes
- Rate limiting and availability issues
- Inconsistent response quality
- Lack of SLA guarantees

### 3. Provisioning External Dependencies

**Directive**: Set up all external services before Railway deployment.

#### Google Firestore Setup

```bash
# Firestore Production Provisioning Checklist

## 1. Create Production Project
- [ ] Create GCP project: deonderbuik-prod
- [ ] Enable Firestore API
- [ ] Select europe-west1 as location
- [ ] Choose Native mode (not Datastore mode)

## 2. Configure Security Rules
```

```javascript
// firestore.rules
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    // Events collection - read-only from Railway services
    match /events/{document=**} {
      allow read: if request.auth != null &&
        request.auth.token.service_account == true;
      allow write: if request.auth != null &&
        request.auth.token.service_account == true &&
        request.auth.token.email == "enrichment-worker@deonderbuik-prod.iam.gserviceaccount.com";
    }

    // Cache collection - managed by services
    match /cache/{document=**} {
      allow read: if request.auth != null &&
        request.auth.token.service_account == true;
      allow write: if request.auth != null &&
        request.auth.token.service_account == true;
      // TTL cleanup
      allow delete: if request.auth != null &&
        request.auth.token.service_account == true &&
        resource.data.expires_at < request.time;
    }

    // Metrics collection - write-only for monitoring
    match /metrics/{document=**} {
      allow write: if request.auth != null &&
        request.auth.token.service_account == true;
      allow read: if request.auth != null &&
        request.auth.token.admin == true;
    }
  }
}
```

```bash
## 3. Create Service Account
- [ ] Create service account: enrichment-worker@deonderbuik-prod.iam.gserviceaccount.com
- [ ] Grant roles:
  - [ ] Cloud Firestore User
  - [ ] Cloud Tasks Enqueuer
  - [ ] Monitoring Metric Writer
- [ ] Generate JSON key
- [ ] Add key to Railway secrets as GCP_SERVICE_ACCOUNT_KEY

## 4. Create Indexes
```

```json
// firestore.indexes.json
{
  "indexes": [
    {
      "collectionGroup": "events",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "date", "order": "DESCENDING" },
        { "fieldPath": "enriched", "order": "ASCENDING" }
      ]
    },
    {
      "collectionGroup": "cache",
      "queryScope": "COLLECTION",
      "fields": [
        { "fieldPath": "key", "order": "ASCENDING" },
        { "fieldPath": "expires_at", "order": "ASCENDING" }
      ]
    }
  ]
}
```

#### Google Cloud Tasks Setup

```bash
# Cloud Tasks Production Provisioning Checklist

## 1. Enable Cloud Tasks API
- [ ] Enable API in deonderbuik-prod project
- [ ] Select europe-west1 region

## 2. Create Production Queue
```

```python
# scripts/setup_cloud_tasks.py
from google.cloud import tasks_v2
import json

def setup_production_queue():
    """Create and configure production Cloud Tasks queue."""

    client = tasks_v2.CloudTasksClient()
    parent = "projects/deonderbuik-prod/locations/europe-west1"

    queue_config = {
        "name": f"{parent}/queues/enrichment-prod",
        "rate_limits": {
            "max_dispatches_per_second": 10,
            "max_concurrent_dispatches": 100
        },
        "retry_config": {
            "max_attempts": 5,
            "max_retry_duration": {"seconds": 3600},  # 1 hour
            "min_backoff": {"seconds": 10},
            "max_backoff": {"seconds": 300},  # 5 minutes
            "max_doublings": 4
        },
        "stackdriver_logging_config": {
            "sampling_ratio": 0.1  # Log 10% of tasks
        }
    }

    try:
        queue = client.create_queue(
            parent=parent,
            queue=queue_config
        )
        print(f"Created queue: {queue.name}")
    except Exception as e:
        print(f"Queue may already exist: {e}")

    return queue_config

if __name__ == "__main__":
    setup_production_queue()
```

```bash
## 3. Configure IAM
- [ ] Grant service account Cloud Tasks Enqueuer role
- [ ] Set up task authentication
- [ ] Configure dead letter queue

## 4. Verify Setup
- [ ] Test task creation
- [ ] Verify retry behavior
- [ ] Check monitoring integration
```

#### Pinecone Vector Database Setup

```bash
# Pinecone Production Provisioning Checklist

## 1. Create Production Index
- [ ] Log into Pinecone console
- [ ] Create index: deonderbuik-prod
- [ ] Configuration:
  - [ ] Dimensions: Configure based on embedding model (see ai/config/models.py)
  - [ ] Metric: cosine
  - [ ] Pods: 1 (scale as needed)
  - [ ] Region: us-east-1

## 2. Configure Access
- [ ] Generate API key for production
- [ ] Add to Railway secrets as PINECONE_API_KEY
- [ ] Set up monitoring alerts

## 3. Initialize Collections
- [ ] events_embeddings
- [ ] artist_embeddings
- [ ] venue_embeddings
```

#### External API Services Setup

```bash
# External APIs Production Checklist

## OpenRouter
- [ ] Create production API key
- [ ] Set spending limits
- [ ] Configure allowed models
- [ ] Enable monitoring
- [ ] Add to Railway as OPENROUTER_API_KEY

## Tavily Search
- [ ] Create production API key
- [ ] Set rate limits
- [ ] Configure search depth
- [ ] Add to Railway as TAVILY_API_KEY

## Sentry (Error Tracking)
- [ ] Create production project
- [ ] Configure release tracking
- [ ] Set up alerts
- [ ] Add DSN to Railway as SENTRY_DSN
```

### 4. Database & Storage Setup

**Directive**: Use Railway's managed services for persistence.

```python
# infra/railway/database_setup.py
class DatabaseSetup:
    """Configure Railway database services."""

    @staticmethod
    async def setup_redis():
        """Configure Redis for caching."""

        redis_config = {
            "maxmemory": "512mb",
            "maxmemory-policy": "allkeys-lru",
            "save": "",  # Disable persistence for cache
            "tcp-keepalive": 60,
            "timeout": 300
        }

        # Railway will provision Redis with these settings
        return redis_config

    @staticmethod
    async def setup_postgres():
        """Configure PostgreSQL for persistent data."""

        postgres_config = {
            "max_connections": 100,
            "shared_buffers": "256MB",
            "effective_cache_size": "1GB",
            "work_mem": "4MB",
            "maintenance_work_mem": "64MB"
        }

        # Create required schemas
        schemas = [
            "CREATE SCHEMA IF NOT EXISTS cache",
            "CREATE SCHEMA IF NOT EXISTS metrics",
            "CREATE SCHEMA IF NOT EXISTS sessions"
        ]

        return postgres_config, schemas

    @staticmethod
    async def verify_external_services():
        """Verify external service connections."""

        checks = {
            "pinecone": await check_pinecone_connection(),
            "firestore": await check_firestore_connection(),
            "cloud_tasks": await check_cloud_tasks_connection(),
            "openrouter": await check_openrouter_api(),
            "tavily": await check_tavily_api()
        }

        failed = [k for k, v in checks.items() if not v]
        if failed:
            raise RuntimeError(f"Failed to connect to: {', '.join(failed)}")

        return checks
```

**Why This Storage Strategy**:

- Railway manages Redis/Postgres
- External services for specialized needs
- Clear data locality
- Backup strategies per service

### 5. Deployment Pipeline (Enhanced Metrics)

**Directive**: Implement blue-green deployment with specific metric-based rollout criteria.

```python
# infra/railway/deploy.py
class DeploymentPipeline:
    """Manage Railway deployments with metric-based rollouts."""

    def __init__(self):
        self.railway_token = os.getenv("RAILWAY_TOKEN")
        self.project_id = os.getenv("RAILWAY_PROJECT_ID")
        self.metrics_client = MetricsClient()

    async def deploy(self, service: str, version: str):
        """Deploy service with blue-green strategy and metric validation."""

        # 1. Build new version
        build_id = await self.trigger_build(service, version)
        await self.wait_for_build(build_id)

        # 2. Run pre-deployment checks
        await self.run_pre_deploy_checks(service, version)

        # 3. Capture baseline metrics
        baseline_metrics = await self.capture_baseline_metrics(service)

        # 4. Deploy to staging slot
        staging_url = await self.deploy_to_staging(service, build_id)

        # 5. Run smoke tests
        if not await self.run_smoke_tests(staging_url):
            await self.rollback(service)
            raise RuntimeError("Smoke tests failed")

        # 6. Gradual traffic shift with metric monitoring
        await self.shift_traffic(service, percentage=10)
        await asyncio.sleep(60)  # Monitor for 1 minute

        # Check metrics after initial rollout
        if await self.check_metrics(service, baseline_metrics, version):
            await self.shift_traffic(service, percentage=50)
            await asyncio.sleep(60)

            # Final metric check before full rollout
            if await self.check_metrics(service, baseline_metrics, version):
                await self.shift_traffic(service, percentage=100)
            else:
                await self.rollback(service)
                raise RuntimeError("Metrics degradation detected at 50% rollout")
        else:
            await self.rollback(service)
            raise RuntimeError("Metrics degradation detected at 10% rollout")

        # 7. Cleanup old version
        await self.cleanup_old_version(service)

        return {
            "service": service,
            "version": version,
            "status": "deployed",
            "url": staging_url,
            "metrics": await self.get_deployment_metrics(service, version)
        }

    async def check_metrics(self, service: str, baseline: dict, version: str) -> bool:
        """
        Implement metric-based rollout criteria.

        Triggers rollback if after 60 seconds:
        - P95 latency has increased by more than 20% OR
        - HTTP 5xx error rate exceeds 1% OR
        - Memory usage increased by more than 30% OR
        - CPU usage increased by more than 40%
        """

        current_metrics = await self.metrics_client.query({
            "service": service,
            "version": version,
            "duration": "60s",
            "metrics": [
                "http_request_duration_p95",
                "http_5xx_rate",
                "memory_usage_percent",
                "cpu_usage_percent"
            ]
        })

        # Calculate degradation
        checks = {
            "latency": {
                "current": current_metrics.get("http_request_duration_p95", 0),
                "baseline": baseline.get("http_request_duration_p95", 0),
                "threshold": 1.2,  # 20% increase
                "comparison": "ratio"
            },
            "error_rate": {
                "current": current_metrics.get("http_5xx_rate", 0),
                "baseline": 0,
                "threshold": 0.01,  # 1% error rate
                "comparison": "absolute"
            },
            "memory": {
                "current": current_metrics.get("memory_usage_percent", 0),
                "baseline": baseline.get("memory_usage_percent", 0),
                "threshold": 1.3,  # 30% increase
                "comparison": "ratio"
            },
            "cpu": {
                "current": current_metrics.get("cpu_usage_percent", 0),
                "baseline": baseline.get("cpu_usage_percent", 0),
                "threshold": 1.4,  # 40% increase
                "comparison": "ratio"
            }
        }

        failures = []
        for metric_name, check in checks.items():
            if check["comparison"] == "ratio":
                if check["baseline"] > 0:
                    ratio = check["current"] / check["baseline"]
                    if ratio > check["threshold"]:
                        failures.append(
                            f"{metric_name}: {ratio:.2f}x baseline "
                            f"(current: {check['current']:.2f}, "
                            f"baseline: {check['baseline']:.2f})"
                        )
            else:  # absolute comparison
                if check["current"] > check["threshold"]:
                    failures.append(
                        f"{metric_name}: {check['current']:.2%} "
                        f"exceeds threshold of {check['threshold']:.2%}"
                    )

        if failures:
            logger.error(f"Metric validation failed for {service} v{version}:")
            for failure in failures:
                logger.error(f"  - {failure}")
            return False

        logger.info(f"Metrics validated successfully for {service} v{version}")
        return True

    async def capture_baseline_metrics(self, service: str) -> dict:
        """Capture baseline metrics before deployment."""

        return await self.metrics_client.query({
            "service": service,
            "duration": "5m",  # Average over 5 minutes
            "metrics": [
                "http_request_duration_p95",
                "memory_usage_percent",
                "cpu_usage_percent"
            ]
        })

    async def run_smoke_tests(self, url: str) -> bool:
        """Run comprehensive smoke tests against deployment."""

        tests = [
            self.test_health_endpoint(url),
            self.test_api_endpoints(url),
            self.test_database_connection(url),
            self.test_cache_connection(url),
            self.test_external_services(url)
        ]

        results = await asyncio.gather(*tests, return_exceptions=True)

        failures = [r for r in results if isinstance(r, Exception)]
        if failures:
            logger.error(f"Smoke test failures: {failures}")
            return False

        return True

    async def rollback(self, service: str):
        """Rollback to previous version."""

        logger.warning(f"Rolling back {service}")

        # Shift traffic back to old version
        await self.shift_traffic(service, percentage=0, target="old")

        # Mark deployment as failed
        await self.mark_deployment_failed(service)

        # Send alerts
        await self.send_rollback_alert(service)
```

**Why These Specific Metrics**:

- P95 latency: User experience indicator
- 5xx error rate: System health indicator
- Memory usage: Resource efficiency
- CPU usage: Performance indicator

### 6. Monitoring & Observability

**Directive**: Implement comprehensive monitoring with Railway's integrations.

```python
# infra/monitoring/setup.py
class MonitoringSetup:
    """Configure monitoring and observability."""

    @staticmethod
    def setup_logging():
        """Configure structured logging to Railway logs."""

        import structlog

        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )

    @staticmethod
    def setup_metrics():
        """Configure Prometheus metrics."""

        from prometheus_client import Counter, Histogram, Gauge

        # Define metrics
        metrics = {
            "requests_total": Counter(
                "http_requests_total",
                "Total HTTP requests",
                ["method", "endpoint", "status"]
            ),
            "request_duration": Histogram(
                "http_request_duration_seconds",
                "HTTP request duration",
                ["method", "endpoint"],
                buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
            ),
            "active_sessions": Gauge(
                "active_sessions",
                "Number of active sessions"
            ),
            "cache_hit_rate": Gauge(
                "cache_hit_rate",
                "Cache hit rate percentage"
            ),
            "enrichment_queue_size": Gauge(
                "enrichment_queue_size",
                "Number of pending enrichment jobs"
            ),
            "llm_api_calls": Counter(
                "llm_api_calls_total",
                "Total LLM API calls",
                ["model", "status"]
            ),
            "llm_api_latency": Histogram(
                "llm_api_latency_seconds",
                "LLM API call latency",
                ["model"]
            )
        }

        return metrics

    @staticmethod
    def setup_error_tracking():
        """Configure error tracking with Sentry."""

        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.redis import RedisIntegration

        sentry_sdk.init(
            dsn=os.getenv("SENTRY_DSN"),
            environment=os.getenv("ENVIRONMENT"),
            integrations=[
                FastApiIntegration(transaction_style="endpoint"),
                RedisIntegration()
            ],
            traces_sample_rate=0.1,  # 10% of transactions
            profiles_sample_rate=0.1,  # 10% profiling
            before_send=lambda event, hint: filter_sensitive_data(event)
        )

    @staticmethod
    def setup_health_checks():
        """Configure health check endpoints."""

        from fastapi import FastAPI

        app = FastAPI()

        @app.get("/health")
        async def health():
            """Basic health check."""
            return {"status": "healthy"}

        @app.get("/health/detailed")
        async def detailed_health():
            """Detailed health check."""

            checks = {
                "database": await check_database(),
                "cache": await check_cache(),
                "vector_db": await check_vector_db(),
                "firestore": await check_firestore(),
                "cloud_tasks": await check_cloud_tasks(),
                "external_apis": await check_external_apis()
            }

            status = "healthy" if all(checks.values()) else "unhealthy"

            return {
                "status": status,
                "checks": checks,
                "version": os.getenv("DEPLOYMENT_VERSION"),
                "uptime": get_uptime()
            }
```

### 7. CI/CD Integration (Unified Deployment)

**Directive**: Automate deployment pipeline with atomic multi-service deployment.

```yaml
# .github/workflows/deploy.yml
name: Deploy to Railway

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

env:
  RAILWAY_TOKEN: ${{ secrets.RAILWAY_TOKEN }}

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: "3.11"

      - name: Install Poetry
        run: pip install poetry

      - name: Install dependencies
        run: poetry install

      - name: Run tests
        run: poetry run pytest --cov=de_onderbuik_v3 --cov-report=xml

      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml

  deploy-staging:
    needs: test
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Install Railway CLI
        run: npm install -g @railway/cli

      - name: Deploy to Staging
        run: |
          railway up --service deonderbuik-staging \
            --environment staging \
            --detach

      - name: Run E2E Tests
        run: poetry run pytest tests/e2e/

  deploy-production:
    needs: test
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Install Railway CLI
        run: npm install -g @railway/cli

      - name: Unified Production Deployment
        run: |
          # Deploy both services as atomic operation
          ./scripts/deploy_production.sh
```

```bash
#!/bin/bash
# scripts/deploy_production.sh

set -e  # Exit on any error

echo "Starting unified production deployment..."

# Function to check deployment status
check_deployment() {
    local service=$1
    local max_attempts=30
    local attempt=0

    while [ $attempt -lt $max_attempts ]; do
        if railway status --service $service --json | jq -r '.status' | grep -q "ACTIVE"; then
            echo "✓ $service is active"
            return 0
        fi
        echo "Waiting for $service... (attempt $((attempt+1))/$max_attempts)"
        sleep 10
        attempt=$((attempt+1))
    done

    echo "✗ $service failed to become active"
    return 1
}

# Deploy services in parallel but wait for both
echo "Deploying app service..."
railway up --service deonderbuik-app \
    --environment production \
    --detach &
APP_PID=$!

echo "Deploying worker service..."
railway up --service deonderbuik-worker \
    --environment production \
    --detach &
WORKER_PID=$!

# Wait for both deployments to complete
wait $APP_PID
APP_RESULT=$?

wait $WORKER_PID
WORKER_RESULT=$?

# Check if both succeeded
if [ $APP_RESULT -ne 0 ] || [ $WORKER_RESULT -ne 0 ]; then
    echo "Deployment failed. Rolling back..."
    railway rollback --service deonderbuik-app --environment production
    railway rollback --service deonderbuik-worker --environment production
    exit 1
fi

# Verify both services are healthy
echo "Verifying deployment health..."

if ! check_deployment "deonderbuik-app"; then
    echo "App service health check failed. Rolling back..."
    railway rollback --service deonderbuik-app --environment production
    railway rollback --service deonderbuik-worker --environment production
    exit 1
fi

if ! check_deployment "deonderbuik-worker"; then
    echo "Worker service health check failed. Rolling back..."
    railway rollback --service deonderbuik-app --environment production
    railway rollback --service deonderbuik-worker --environment production
    exit 1
fi

# Run post-deployment verification
echo "Running post-deployment verification..."
python scripts/verify_deployment.py

echo "✓ Production deployment completed successfully!"
```

**Why Unified Deployment**:

- Atomic operation ensures consistency
- Parallel deployment reduces time
- Automatic rollback on failure
- Comprehensive health verification

### 8. Performance Optimization (With Static Files)

**Directive**: Optimize for Railway's infrastructure with proper static file handling.

```python
# infra/railway/optimize.py
class RailwayOptimizations:
    """Railway-specific optimizations."""

    @staticmethod
    def configure_uvicorn():
        """Optimize Uvicorn for Railway."""

        return {
            "workers": int(os.getenv("WORKERS", 4)),
            "worker_class": "uvicorn.workers.UvicornWorker",
            "access_log": False,  # Use Railway logs
            "use_colors": False,  # JSON logs
            "loop": "uvloop",  # Faster event loop
            "http": "httptools",  # Faster HTTP parsing
            "backlog": 2048,
            "limit_concurrency": 1000,
            "timeout_keep_alive": 5,
            "ssl_keyfile": None,  # Railway handles SSL
            "ssl_certfile": None
        }

    @staticmethod
    def configure_static_files():
        """Configure static file serving via Railway CDN."""

        return {
            "static_url": "https://cdn.railway.app/",
            "static_root": "collected_static",
            "cache_control": "public, max-age=31536000, immutable",
            "compress": True,
            "etag": True,
            "gzip_types": [
                "text/css",
                "text/javascript",
                "application/javascript",
                "application/json",
                "image/svg+xml"
            ]
        }

    @staticmethod
    def collect_static_files():
        """Collect all static files for CDN serving."""

        import shutil
        from pathlib import Path

        static_dirs = [
            "de_onderbuik_v3/static",
            "de_onderbuik_v3/ui/static",
            "de_onderbuik_v3/api/static"
        ]

        output_dir = Path("collected_static")
        output_dir.mkdir(exist_ok=True)

        for static_dir in static_dirs:
            source = Path(static_dir)
            if source.exists():
                for file in source.rglob("*"):
                    if file.is_file():
                        # Maintain directory structure
                        relative_path = file.relative_to(source)
                        dest = output_dir / relative_path
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(file, dest)

                        # Add hash to filename for cache busting
                        if file.suffix in ['.css', '.js']:
                            add_file_hash(dest)

        print(f"Collected static files to {output_dir}")
        return output_dir

    @staticmethod
    def configure_database_pool():
        """Optimize database connections."""

        return {
            "pool_size": 20,
            "max_overflow": 10,
            "pool_pre_ping": True,
            "pool_recycle": 3600,
            "echo": False,  # Disable SQL logging in production
            "connect_args": {
                "connect_timeout": 10,
                "command_timeout": 10,
                "server_settings": {
                    "jit": "on",
                    "max_parallel_workers_per_gather": 2
                }
            }
        }
```

```makefile
# Makefile additions
collect-static:
	@echo "Collecting static files..."
	@python -m infra.railway.optimize collect_static_files
	@echo "Compressing static files..."
	@find collected_static -type f \( -name "*.css" -o -name "*.js" \) -exec gzip -9 -k {} \;
	@echo "Static files ready for CDN"

start-production: collect-static
	@echo "Starting production server..."
	@uvicorn api.main:app --host 0.0.0.0 --port $(PORT) --workers $(WORKERS)
```

**Why Static File Collection**:

- Leverages Railway CDN for performance
- Reduces application server load
- Enables aggressive caching
- Improves page load times

## Repository Structure for Phase 8

```
de_onderbuik_v3/
│
├── infra/                      # [EXTEND]
│   ├── railway/               # [CREATE] Railway configs
│   │   ├── railway.toml      # Root config (defines both services)
│   │   ├── railway-app.toml  # App service config
│   │   ├── railway-worker.toml # Worker service config
│   │   ├── services.py       # Service definitions
│   │   ├── env_config.py     # Environment setup
│   │   ├── deploy.py         # Deployment logic with metrics
│   │   └── optimize.py       # Optimizations & static collection
│   ├── monitoring/            # [CREATE] Monitoring setup
│   │   ├── __init__.py
│   │   ├── setup.py          # Monitoring config
│   │   ├── alerts.py         # Alert rules
│   │   └── dashboards.json   # Grafana dashboards
│   ├── external/             # [CREATE] External service setup
│   │   ├── firestore_setup.py
│   │   ├── cloud_tasks_setup.py
│   │   └── pinecone_setup.py
│   └── scripts/              # [CREATE] Deployment scripts
│       ├── deploy_production.sh  # Unified deployment
│       ├── rollback.sh       # Rollback script
│       ├── verify.py         # Verification script
│       └── setup_external.py # External deps setup
│
├── .github/                   # [CREATE] GitHub Actions
│   └── workflows/
│       ├── deploy.yml        # Deployment workflow
│       ├── test.yml          # Test workflow
│       └── release.yml       # Release workflow
│
├── collected_static/         # [GENERATED] Static files for CDN
├── Dockerfile                # [CREATE] Container config
├── docker-compose.yml        # [CREATE] Local development
├── Makefile                  # [EXTEND] Deployment commands
├── nixpacks.toml            # [CREATE] Nixpacks config
└── firestore.rules          # [CREATE] Security rules
```

### File Creation Priority

1. **First Priority (Core Deployment)**:

   - `infra/railway/railway.toml` - Root configuration
   - `infra/railway/env_config.py` - Environment setup with validation
   - `.github/workflows/deploy.yml` - CI/CD pipeline
   - `scripts/deploy_production.sh` - Unified deployment script
   - `Dockerfile` - Container definition

2. **Second Priority (Service Configs)**:

   - `infra/railway/railway-app.toml` - App service config
   - `infra/railway/railway-worker.toml` - Worker config
   - `infra/railway/services.py` - Service definitions
   - `infra/monitoring/setup.py` - Monitoring
   - `infra/external/*.py` - External service setup

3. **Third Priority (Operations)**:
   - `infra/railway/deploy.py` - Deployment with metrics
   - `infra/railway/optimize.py` - Static file collection
   - `infra/scripts/verify.py` - Verification
   - `infra/monitoring/alerts.py` - Alerting
   - `firestore.rules` - Security rules

## Implementation Checklist

1. **External Dependencies Setup**

   - [ ] Provision Google Firestore production instance
   - [ ] Configure Firestore security rules
   - [ ] Create Cloud Tasks queue with retry policies
   - [ ] Set up Pinecone production index
   - [ ] Generate production API keys for all services
   - [ ] Create service accounts with appropriate IAM roles

2. **Railway Setup**

   - [ ] Create Railway project
   - [ ] Configure app and worker services
   - [ ] Set up staging and production environments
   - [ ] Add all secrets and environment variables
   - [ ] Validate no experimental models in production

3. **Service Configuration**

   - [ ] App service config with unified web/API
   - [ ] Worker service config
   - [ ] Database services (Redis, Postgres)
   - [ ] Static file collection setup

4. **Deployment Pipeline**

   - [ ] GitHub Actions setup with unified deployment
   - [ ] Staging environment testing
   - [ ] Production deployment with metrics validation
   - [ ] Rollback procedures with automatic triggers
   - [ ] Post-deployment verification

5. **Monitoring**
   - [ ] Logging configuration with structured JSON
   - [ ] Metrics collection with specific thresholds
   - [ ] Error tracking via Sentry
   - [ ] Alerting rules for metric degradation
   - [ ] Health check endpoints

## Testing Requirements

```python
# Deployment tests:
- Health checks pass for both services
- Database connections work
- Cache connections work
- External APIs accessible (Firestore, Cloud Tasks, Pinecone)
- SSL certificates valid
- Domain routing works
- Static files served via CDN
- Metric-based rollback triggers correctly
- Unified deployment maintains consistency
```

## Common Pitfalls to Avoid

1. **Don't use experimental models in production** - Always validate model selection
2. **Don't deploy services independently** - Use unified deployment script
3. **Don't skip external service provisioning** - Set up before Railway deployment
4. **Don't hardcode URLs** - Use environment variables
5. **Don't skip health checks** - Critical for stability
6. **Don't ignore monitoring** - Set up metric thresholds from day one
7. **Don't deploy without static collection** - Run `make collect-static`
8. **Don't forget to validate metrics** - Implement specific rollback criteria

## Success Criteria

- ✅ Both services (app, worker) deployed successfully
- ✅ Zero downtime deployments with metric validation
- ✅ Automatic rollback triggers on metric degradation
- ✅ All external services provisioned and connected
- ✅ Production uses stable, non-experimental LLM models
- ✅ Static files served via Railway CDN
- ✅ Unified deployment completes in < 5 minutes
- ✅ SSL/TLS configured for all domains
- ✅ Monitoring and alerting operational

## Post-Deployment Tasks

1. **Verification**

   - Run comprehensive smoke tests
   - Check all endpoints (health, API, worker)
   - Verify data flow through enrichment pipeline
   - Test user journeys end-to-end
   - Validate static file serving

2. **Monitoring Setup**

   - Configure metric-based alerts
   - Set up Grafana dashboards
   - Test error tracking in Sentry
   - Verify structured logging
   - Check metric thresholds trigger correctly

3. **Documentation**
   - Update README with production URLs
   - Document runbooks for common issues
   - Create incident response procedures
   - Update API documentation
   - Document external service dependencies

This completes the revised deployment phase, providing a production-hardened, simplified, and fully specified deployment plan for De Onderbuik v3!
