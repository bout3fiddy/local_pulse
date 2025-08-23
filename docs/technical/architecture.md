# Architecture Overview

This document provides a comprehensive overview of the Local Pulse system architecture, including core components, data flow, and integration patterns.

## System Overview

Local Pulse is an AI-powered event poster analysis system built with a **Full Agentic Architecture** using LangGraph and LangChain. All operations are orchestrated through an intelligent agent that dynamically selects and executes tools based on reasoning about user needs.

```mermaid
graph TB
    subgraph "Input Sources"
        A[WhatsApp Images]
        B[Python API Calls]
        C[CLI Tools]
        D[Direct URLs]
    end

    subgraph "Core Processing Pipeline"
        E[Image Preprocessing]
        F[Poster Detection]
        G[LLM Analysis]
        H[Data Validation]
        I[Confidence Scoring]
    end

    subgraph "External Services"
        J[Replicate API<br/>Grounding DINO]
        K[OpenRouter API<br/>LLM Providers]
        L[Google Cloud Storage]
        M[Google Firestore]
        N[Twilio WhatsApp]
    end

    subgraph "Output Interfaces"
        O[Structured JSON]
        P[WhatsApp Messages]
        Q[File Storage]
        R[Database Records]
    end

    A --> E
    B --> E
    C --> E
    D --> E

    E --> F
    F --> J
    J --> G
    G --> K
    K --> H
    H --> I

    I --> O
    O --> P
    O --> Q
    O --> R

    L --> Q
    M --> R
    N --> P
```

## Core Components

### 1. Application Layer (`local_pulse/app/`)

**FastAPI Web Application**

- **Purpose**: HTTP server for WhatsApp webhook integration
- **Key Files**:
  - `main.py` - FastAPI application and webhook endpoints
  - `tasks.py` - Background task processing
  - `config.py` - Application configuration
- **Responsibilities**:
  - Webhook message handling
  - Background task orchestration
  - Response generation
  - Error handling and logging

### 2. Service Layer (`local_pulse/services/`)

**Poster Detection Service** (`poster_detection.py`)

- **Purpose**: Identify and extract poster regions from images
- **Technology**: Replicate Grounding DINO API
- **Key Features**:
  - Language-based object detection
  - Configurable confidence thresholds
  - Bounding box validation and refinement
  - Graceful fallback to full image analysis

**Multimodal Analysis Service** (`llm_interpret_poster_and_create_json.py`)

- **Purpose**: Extract structured event data from poster images
- **Technology**: OpenRouter multimodal LLMs
- **Key Features**:
  - Multiple LLM provider support (Gemini, Claude, GPT-4V)
  - Structured prompt engineering
  - JSON schema validation
  - Confidence scoring based on completeness

**Event Search Service** (`event_search.py`)

- **Purpose**: Query and filter stored event data
- **Technology**: Google Firestore
- **Key Features**:
  - Advanced filtering (date, venue, artist, price)
  - Full-text search capabilities
  - Result ranking and relevance scoring

**Conversational Response Service** (`conversational_responses.py`)

- **Purpose**: Generate natural language responses
- **Technology**: OpenRouter text generation
- **Key Features**:
  - Context-aware response generation
  - WhatsApp-optimized formatting
  - Emoji integration
  - Error message generation

**Query Parser Service** (`query_parser.py`)

- **Purpose**: Parse natural language queries into structured filters
- **Technology**: Rule-based parsing with LLM assistance
- **Key Features**:
  - Date range extraction
  - Venue and artist identification
  - Price range parsing
  - Event type classification

### 3. Utility Layer (`local_pulse/utils/`)

**Image Processing** (`image_processing.py`)

- **Purpose**: Image manipulation and validation
- **Technology**: OpenCV, PIL
- **Key Features**:
  - Format validation and conversion
  - Size optimization
  - Metadata extraction

**File Operations** (`file_operations.py`)

- **Purpose**: File system operations and batch processing
- **Key Features**:
  - Directory traversal
  - File type detection
  - Batch processing utilities

**Configuration Validation** (`config_validation.py`)

- **Purpose**: Environment and configuration validation
- **Key Features**:
  - API key validation
  - Service connectivity checks
  - Configuration completeness verification

### 4. Core Module (`local_pulse/`)

**Main Module** (`__init__.py`)

- **Purpose**: Public API interface
- **Key Features**:
  - Simple function-based API
  - Configuration management
  - Error handling abstractions

**Configuration System** (`config.py`)

- **Purpose**: Centralized configuration management
- **Key Features**:
  - Environment variable integration
  - Default value management
  - Service-specific configurations

**Logging System** (`logger.py`)

- **Purpose**: Comprehensive logging and monitoring
- **Key Features**:
  - Structured logging
  - Performance timing
  - API call tracking
  - Error context preservation

**Prompt Management** (`prompt.py`)

- **Purpose**: LLM prompt templates and management
- **Key Features**:
  - Template system
  - Dynamic prompt generation
  - Version control for prompts

## Data Flow Architecture

### 1. Image Processing Pipeline

```mermaid
sequenceDiagram
    participant U as User/Client
    participant A as Application
    participant P as Poster Detection
    participant L as LLM Analysis
    participant S as Storage
    participant R as Response

    U->>A: Submit Image
    A->>A: Validate Input
    A->>P: Detect Posters
    P->>P: Process with DINO
    P->>L: Send Poster Crops
    L->>L: Analyze with LLM
    L->>L: Validate & Score
    L->>S: Store Results
    S->>R: Generate Response
    R->>U: Return Results
```

### 2. WhatsApp Integration Flow

```mermaid
sequenceDiagram
    participant W as WhatsApp User
    participant T as Twilio
    participant A as Application
    participant B as Background Tasks
    participant S as Services
    participant D as Database

    W->>T: Send Image
    T->>A: Webhook Call
    A->>W: Acknowledgment
    A->>B: Queue Processing
    B->>S: Process Image
    S->>D: Store Results
    S->>B: Return Data
    B->>T: Send Response
    T->>W: Deliver Message
```

### 3. Conversational Query Flow

```mermaid
sequenceDiagram
    participant U as User
    participant Q as Query Parser
    participant S as Search Service
    participant D as Database
    participant R as Response Generator

    U->>Q: Natural Language Query
    Q->>Q: Parse & Extract Filters
    Q->>S: Structured Search
    S->>D: Database Query
    D->>S: Results
    S->>R: Format for Response
    R->>U: Natural Language Answer
```

## Integration Architecture

### External Service Dependencies

**Replicate API (Poster Detection)**

- **Model**: Grounding DINO object detection
- **Usage**: Poster region identification
- **Fallback**: Full image analysis
- **Rate Limits**: API-dependent
- **Cost**: ~$0.001-0.01 per detection

**OpenRouter API (LLM Analysis)**

- **Models**: Gemini 2.5 Flash Lite, Claude 3.5 Sonnet, GPT-4V
- **Usage**: Image analysis and text generation
- **Fallback**: Model switching
- **Rate Limits**: Provider-dependent
- **Cost**: ~$0.01-0.05 per analysis

**Google Cloud Platform**

- **Storage**: Google Cloud Storage for image persistence
- **Database**: Firestore for event data storage
- **Authentication**: Service account-based
- **Fallback**: Local file storage (development)

**Twilio WhatsApp**

- **Purpose**: WhatsApp messaging integration
- **Usage**: Webhook handling and message sending
- **Fallback**: Direct API responses
- **Cost**: Free for sandbox, paid for production

### Configuration Management

**Environment-Based Configuration**

```python
# Core configuration pattern
class Settings:
    # API Keys
    OPENROUTER_API_KEY: str
    REPLICATE_API_KEY: str

    # GCP Configuration
    GCP_PROJECT_ID: str
    GCS_BUCKET_NAME: str

    # Twilio Configuration
    TWILIO_ACCOUNT_SID: str
    TWILIO_AUTH_TOKEN: str

    # Processing Configuration
    CONFIDENCE_THRESHOLD: float = 0.4
    MAX_TOKENS: int = 3000
    TEMPERATURE: float = 0.1
```

**Runtime Configuration**

```python
# Dynamic configuration per request
config = {
    'confidence_threshold': 0.6,
    'openrouter_model': 'anthropic/claude-3.5-sonnet',
    'max_tokens': 4000,
    'enable_fallback': True
}
```

## Deployment Architecture

### Railway Deployment (Production)

```mermaid
graph TB
    subgraph "Railway Platform"
        A[Git Repository]
        B[Build Process]
        C[Container Runtime]
        D[Health Checks]
    end

    subgraph "External Services"
        E[Google Cloud Storage]
        F[Google Firestore]
        G[Replicate API]
        H[OpenRouter API]
        I[Twilio WhatsApp]
    end

    subgraph "Monitoring"
        J[Application Logs]
        K[Performance Metrics]
        L[Error Tracking]
    end

    A --> B
    B --> C
    C --> D

    C --> E
    C --> F
    C --> G
    C --> H
    C --> I

    C --> J
    C --> K
    C --> L
```

**Key Features:**

- **Auto-deployment**: Git-based continuous deployment
- **Environment Management**: Secure environment variable storage
- **Health Monitoring**: Automatic health checks and restarts
- **Scaling**: Automatic request-based scaling
- **Logging**: Centralized log aggregation

### Local Development Architecture

```mermaid
graph TB
    subgraph "Local Environment"
        A[FastAPI Server]
        B[ngrok Tunnel]
        C[Local Storage]
    end

    subgraph "External Services"
        D[Development APIs]
        E[Test Databases]
        F[WhatsApp Sandbox]
    end

    A --> B
    B --> F
    A --> C
    A --> D
    A --> E
```

## Security Architecture

### Authentication & Authorization

**Service Account Authentication**

- Google Cloud Platform access via service account JSON
- Railway-specific environment variable injection
- Secure credential rotation capabilities

**API Key Management**

- Environment variable-based storage
- Service-specific key isolation
- Rate limiting and usage monitoring

### Data Security

**Image Processing Security**

- Temporary image storage with automatic cleanup
- Base64 encoding for API transmission
- No persistent local image storage in production

**Database Security**

- Firestore security rules
- Service account-based access control
- Data encryption at rest and in transit

### Network Security

**HTTPS Enforcement**

- All external API calls over HTTPS
- Webhook endpoint HTTPS requirement
- Certificate validation for all connections

**Input Validation**

- Image format and size validation
- API response validation
- SQL injection prevention (NoSQL database)

## Performance Architecture

### Processing Performance

**Typical Processing Times:**

- Image preprocessing: 100-500ms
- Poster detection: 1-3 seconds
- LLM analysis: 2-5 seconds
- Total end-to-end: 3-8 seconds

**Optimization Strategies:**

- Asynchronous processing for WhatsApp responses
- Background task queuing
- Image size optimization before API calls
- Result caching (planned)

### Scalability Considerations

**Horizontal Scaling:**

- Stateless application design
- External service dependencies
- Database-backed session storage

**Resource Management:**

- Memory-efficient image processing
- Garbage collection optimization
- Connection pooling for external APIs

## Error Handling Architecture

### Graceful Degradation

**Service Failure Handling:**

- Poster detection failure → Full image analysis
- LLM provider failure → Model switching
- Database failure → Local storage fallback
- WhatsApp failure → Direct response logging

**User Experience Protection:**

- Clear error messages
- Processing status updates
- Retry mechanisms with exponential backoff
- Timeout handling

### Monitoring & Alerting

**Application Monitoring:**

- Performance metrics collection
- Error rate tracking
- API usage monitoring
- Health check endpoints

**Operational Monitoring:**

- Resource usage tracking
- External service status monitoring
- Cost tracking and alerts
- Uptime monitoring

## Future Architecture Considerations

### Planned Enhancements

**Caching Layer:**

- Redis for result caching
- Image processing result caching
- API response caching

**Message Queue:**

- Background job processing
- Batch processing optimization
- Priority queue implementation

**Multi-tenancy:**

- Organization-based data isolation
- Per-tenant configuration
- Usage-based billing support

**Real-time Features:**

- WebSocket connections
- Live processing updates
- Real-time collaboration

---
