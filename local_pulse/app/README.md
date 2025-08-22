# Local Pulse App Layer

This directory contains the refactored web application layer for Local Pulse's WhatsApp integration, organized using modern architectural principles with clear separation of concerns.

## 📁 Refactored Directory Structure

```
local_pulse/app/
├── api/                     # Web layer - HTTP request handling
│   ├── __init__.py
│   ├── endpoints.py         # FastAPI endpoint handlers
│   └── router.py            # API route configuration
├── worker/                  # Background processing layer
│   ├── __init__.py
│   ├── background_tasks.py  # Business logic for async processing
│   ├── celery_config.py     # Celery application configuration
│   └── tasks.py             # Celery task definitions
├── infrastructure/          # External service integrations
│   ├── __init__.py
│   ├── gcp.py               # Google Cloud Platform services
│   └── twilio.py            # Twilio WhatsApp integration
├── core/                    # Shared configuration and utilities
│   ├── __init__.py
│   ├── config.py            # Application configuration management
│   └── deployment.py        # Deployment-specific configuration
├── main.py                  # Application entry point
├── config.py                # Backward compatibility import
├── tasks.py                 # Backward compatibility import
├── worker.py                # Backward compatibility import
├── gcp_services.py          # Backward compatibility import
└── railway_config.py        # Backward compatibility import
```

## 🏗️ Architectural Principles

### Separation of Concerns

Each layer has a single, well-defined responsibility:

- **API Layer**: Handles HTTP requests and responses
- **Worker Layer**: Processes background tasks and business logic
- **Infrastructure Layer**: Manages external service connections
- **Core Layer**: Provides shared configuration and utilities

### Decoupling

Core application logic is decoupled from delivery mechanisms:

- Business logic is separated from web framework concerns
- External service integrations are abstracted
- Configuration is centralized and environment-aware

### Clarity

The folder structure is intuitive and makes it easy to locate functionality:

- Web endpoints are in `api/`
- Background processing is in `worker/`
- External integrations are in `infrastructure/`
- Shared concerns are in `core/`

## 🔧 Layer Descriptions

### API Layer (`api/`)

**Purpose**: Handles all web-related concerns and HTTP request processing.

#### Components:

- **`endpoints.py`**: Contains FastAPI endpoint handler functions
- **`router.py`**: Configures API routes and connects them to handlers

#### Key Features:

- **Clean Request Handling**: Translates HTTP requests to service calls
- **Response Formatting**: Handles TwiML responses for WhatsApp
- **Input Validation**: Processes form data from Twilio webhooks
- **Background Task Coordination**: Triggers async processing without blocking

#### Endpoints:

- `GET /health` - Health check for monitoring
- `POST /webhook/whatsapp` - Twilio webhook for WhatsApp messages

### Worker Layer (`worker/`)

**Purpose**: Handles all background task processing and business logic.

#### Components:

- **`background_tasks.py`**: Contains business logic for poster processing and conversational queries
- **`celery_config.py`**: Celery application configuration and settings
- **`tasks.py`**: Celery task definitions for enrichment pipeline

#### Key Features:

- **Async Processing**: Non-blocking image analysis and event enrichment
- **Business Logic Separation**: Core functionality independent of web layer
- **Error Handling**: Comprehensive error recovery and user notification
- **Resource Management**: Proper cleanup of temporary files and connections

#### Core Functions:

- `process_poster_image()` - Downloads and analyzes event posters
- `handle_conversational_query()` - Processes natural language queries
- `enrich_event_task()` - Celery task for venue/artist enrichment

### Infrastructure Layer (`infrastructure/`)

**Purpose**: Manages connections to external platforms and services.

#### Components:

- **`gcp.py`**: Google Cloud Platform service integrations
- **`twilio.py`**: Twilio WhatsApp messaging services

#### Key Features:

- **Service Abstraction**: Clean interfaces for external services
- **Connection Management**: Lazy initialization and resource pooling
- **Error Handling**: Service-specific error handling and retry logic
- **Authentication**: Secure credential management

#### Services:

- **GCP Services**: Firestore, Cloud Storage, client management
- **Twilio Services**: WhatsApp messaging, media handling

### Core Layer (`core/`)

**Purpose**: Provides shared configuration, models, and utilities.

#### Components:

- **`config.py`**: Centralized application configuration using Pydantic
- **`deployment.py`**: Platform-specific deployment configuration

#### Key Features:

- **Environment Management**: Automatic .env file loading and validation
- **Type Safety**: Pydantic-powered configuration with type checking
- **Platform Adaptation**: Railway deployment support with GCP authentication
- **Default Values**: Development-friendly defaults with production validation

### Application Entry Point (`main.py`)

**Purpose**: Simplified application initialization and lifecycle management.

#### Key Features:

- **FastAPI Initialization**: Creates and configures the web application
- **Router Integration**: Includes API routes from the api layer
- **Lifecycle Management**: Handles startup and shutdown events
- **Deployment Setup**: Configures platform-specific environment

## 🔄 Application Flow

```mermaid
graph TD
    A[WhatsApp Message] --> B[API Layer]
    B --> C{Request Type}

    C -->|Image| D[Worker Layer]
    C -->|Query| E[Worker Layer]
    C -->|Health| F[Direct Response]

    D --> G[Infrastructure Layer]
    E --> G[Infrastructure Layer]

    G --> H[External Services]
    H --> I[GCP/Twilio/OpenRouter]

    D --> J[Background Processing]
    E --> K[Conversational Processing]

    J --> L[Response via Infrastructure]
    K --> L[Response via Infrastructure]
```

## 🚀 Deployment Architecture

### Local Development

```bash
# Start the application
uvicorn local_pulse.app.main:app --host 0.0.0.0 --port 8080 --reload

# Start Celery worker
celery -A local_pulse.app.worker.celery_config worker --loglevel=info

# Start Redis
redis-server
```

### Railway Production

- **Automatic Detection**: Platform-specific configuration
- **Environment Setup**: GCP authentication and port configuration
- **Resource Management**: Automatic cleanup on shutdown

## 📊 Benefits of Refactored Architecture

### Maintainability

- **Clear Boundaries**: Each layer has well-defined responsibilities
- **Focused Changes**: Modifications are isolated to relevant layers
- **Easy Navigation**: Intuitive file organization

### Testability

- **Layer Isolation**: Each layer can be tested independently
- **Dependency Injection**: Infrastructure can be mocked easily
- **Business Logic Separation**: Core logic is testable without web framework

### Scalability

- **Horizontal Scaling**: Stateless API layer scales independently
- **Background Processing**: Worker layer can scale based on queue load
- **Service Isolation**: Infrastructure services can be optimized separately

### Development Experience

- **Onboarding**: New developers can understand the structure quickly
- **Feature Development**: Clear places to add new functionality
- **Debugging**: Issues can be traced through architectural layers

## 🔧 Configuration Requirements

### Environment Variables

```bash
# Core Configuration
GCP_PROJECT_ID=your-project-id
GCS_BUCKET_NAME=your-bucket-name
FIRESTORE_COLLECTION=events
TWILIO_ACCOUNT_SID=your-account-sid
TWILIO_AUTH_TOKEN=your-auth-token
TAVILY_API_KEY=your-tavily-key
OPENROUTER_API_KEY=your-openrouter-key
REDIS_URL=redis://localhost:6379

# Deployment Configuration (Railway)
GOOGLE_APPLICATION_CREDENTIALS_JSON={"type":"service_account",...}
RAILWAY_ENVIRONMENT=production
RAILWAY_PROJECT_ID=your-railway-project-id
```

## 📈 Monitoring & Health

### Health Checks

- **API Health**: `GET /health` endpoint for load balancer checks
- **Service Dependencies**: Infrastructure layer provides service status
- **Background Processing**: Celery worker health monitoring

### Logging

- **Structured Logging**: Consistent log format across all layers
- **Layer Context**: Each layer includes relevant context information
- **Error Tracking**: Comprehensive error logging with stack traces

## 🎯 Usage Examples

### API Layer Usage

```python
from local_pulse.app.api.router import router
from fastapi import FastAPI

app = FastAPI()
app.include_router(router)
```

### Worker Layer Usage

```python
from local_pulse.app.worker.background_tasks import process_poster_image

# Process image asynchronously
await process_poster_image("https://media.url", "whatsapp:+1234567890")
```

### Infrastructure Layer Usage

```python
from local_pulse.app.infrastructure.twilio import send_whatsapp_message
from local_pulse.app.infrastructure.gcp import upload_to_gcs

# Send WhatsApp message
send_whatsapp_message("Hello!", "whatsapp:+1234567890")

# Upload to Google Cloud Storage
url = upload_to_gcs("bucket", "local_file.jpg", "remote_file.jpg")
```

### Core Layer Usage

```python
from local_pulse.app.core.config import settings
from local_pulse.app.core.deployment import setup_deployment_environment

# Access configuration
project_id = settings.GCP_PROJECT_ID

# Setup deployment environment
auth_file = setup_deployment_environment()
```

## 🔒 Security Improvements

### Layer Security

- **API Layer**: Input validation and request sanitization
- **Worker Layer**: Secure background processing with error boundaries
- **Infrastructure Layer**: Credential management and service authentication
- **Core Layer**: Configuration validation and secure defaults

### Backward Compatibility

The refactoring maintains full backward compatibility through compatibility import modules:

- `config.py` → `core.config`
- `tasks.py` → `worker.background_tasks`
- `worker.py` → `worker.celery_config`
- `gcp_services.py` → `infrastructure.gcp`
- `railway_config.py` → `core.deployment`

## 🚨 Migration Notes

### Existing Code Compatibility

- All existing imports continue to work through compatibility modules
- No changes required to external code that imports from the app layer
- Gradual migration path available for updating to new import paths

### Future Development

- New features should use the layered architecture
- Existing functionality can be gradually migrated to new structure
- Legacy compatibility modules can be deprecated over time

## 🎉 Conclusion

The refactored app layer provides a solid foundation for scalable development with:

- **Clear Architecture**: Well-defined layers with single responsibilities
- **Modern Practices**: Separation of concerns and dependency injection
- **Developer Experience**: Intuitive organization and easy navigation
- **Production Ready**: Comprehensive error handling and monitoring
- **Backward Compatible**: Seamless transition from previous structure

This architecture supports the growth of Local Pulse while maintaining code quality and developer productivity.
