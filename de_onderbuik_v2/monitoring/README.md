# Phase 7: Monitoring & Observability

This directory contains the comprehensive monitoring and observability infrastructure for De Onderbuik v2, implementing aesthetic logging, real-time cost tracking, performance metrics, and visual dashboards.

## 🎯 Features

### ✨ Enhanced Aesthetic Logging

- **Colorful Console Output**: Rich colors and emojis for better development experience
- **Structured JSON Logs**: Machine-readable logs for production analysis
- **Event-Specific Formatting**: Different visual styles for different event types
- **Environment Awareness**: Different formatting for development vs production
- **Centralized Configuration**: YAML-based logging configuration

### 💰 Real-Time Cost Tracking

- **Multi-Service Support**: OpenRouter, Tavily, Replicate, Firestore, Vertex AI
- **Dynamic Pricing**: Real-time API pricing fetching where available
- **Threshold Alerts**: Configurable cost thresholds with cooldown periods
- **Request-Level Tracking**: Per-request cost breakdown and analysis
- **Optimization Recommendations**: AI-powered cost optimization suggestions

### 📊 Performance Metrics

- **Prometheus Integration**: Industry-standard metrics collection
- **Custom Metrics**: Business-specific metrics for events, workflows, costs
- **Real-Time Monitoring**: Live performance dashboards
- **Health Checks**: System health monitoring and alerting

### 🎛️ Interactive Dashboard

- **Real-Time Visualization**: Live updating dashboard with rich visuals
- **Cost Analytics**: Visual cost breakdown by service and time
- **Performance Monitoring**: Latency, error rates, throughput metrics
- **Log Streaming**: Real-time log display with filtering
- **Alert Management**: Visual alert notifications and history

## 🚀 Quick Start

### 1. Basic Logging Setup

```python
from utils.enhanced_logging import configure_global_logging, get_logger

# Configure global logging
logger = configure_global_logging(
    level="DEBUG",
    environment="development",
    log_dir="logs",
    use_colors=True,
    use_emojis=True
)

# Use structured logging
logger.log_api_call(
    service="openrouter",
    operation="chat_completion",
    request={"prompt": "Hello"},
    response={"text": "Hi there!"},
    duration_ms=1250.5,
    cost_usd=0.0025,
    request_id="req_123"
)
```

### 2. Cost Monitoring

```python
from utils.cost_tracker import initialize_cost_tracker
from monitoring.cost_monitor import create_cost_monitor

# Initialize cost tracking
cost_tracker = initialize_cost_tracker(logger)
cost_monitor = create_cost_monitor(cost_tracker, logger)

# Configure thresholds
cost_monitor.configure_threshold("high_request", 0.50, 0)  # Per request
cost_monitor.configure_threshold("hourly_budget", 10.00, 60)  # Per hour

# Track costs
cost_tracker.track_openrouter_usage(
    model="google/gemini-2.5-flash-lite",
    input_tokens=500,
    output_tokens=200,
    prompt="Extract entities from...",
    response='{"entities": [...]}',
    request_id="req_123"
)

# Check for violations
alerts = await cost_monitor.check_time_window_costs()
```

### 3. Interactive Dashboard

```python
from monitoring.dashboard import create_dashboard

# Create dashboard
dashboard = create_dashboard(cost_monitor, metrics_collector, log_aggregator)

# Start real-time dashboard
await dashboard.start_dashboard(update_interval=5)
```

### 4. CLI Tools

```bash
# Start interactive dashboard
python -m monitoring.cli dashboard --interval 5

# Analyze costs
python -m monitoring.cli analyze-costs --hours 24 --output analysis.json

# Query logs
python -m monitoring.cli query-logs --hours 12 --level ERROR --export errors.json

# System health check
python -m monitoring.cli system-health --hours 24

# Start metrics server
python -m monitoring.cli metrics-server --port 8001
```

## 📁 Directory Structure

```
monitoring/
├── __init__.py
├── README.md                  # This file
├── cli.py                     # CLI tools for monitoring
├── cost_monitor.py           # Real-time cost monitoring and alerts
├── dashboard.py              # Interactive visual dashboard
├── log_aggregator.py         # Log analysis and querying
└── metrics.py                # Prometheus metrics collection

utils/
├── enhanced_logging.py       # Aesthetic logging system
├── cost_tracker.py          # Cost tracking infrastructure
└── logging_config.py        # Legacy logging (still used)

config/
└── logging.yaml              # Centralized logging configuration

examples/
└── monitoring_demo.py        # Comprehensive demonstration
```

## 🎨 Logging Features

### Visual Event Types

Each event type has its own emoji and color scheme:

- 🌐 **API Calls** (blue): External service interactions
- 🤖 **LLM Interactions** (green): Language model processing
- ⚙️ **Workflow Steps** (cyan): Process execution steps
- 💾 **Database Operations** (white): Firestore/database ops
- 💰 **Cost Tracking** (yellow): Billing and cost events
- ⚡ **Cache Operations** (bright): Cache hits/misses
- 👤 **User Actions** (magenta): User-initiated events
- 🖥️ **System Events** (blue): System-level events
- 🔒 **Security** (red): Security-related events
- 📊 **Performance** (green): Performance metrics
- 🔄 **Error Recovery** (yellow): Recovery attempts

### Log Levels with Emojis

- 🔍 **DEBUG** (cyan): Detailed debugging information
- ℹ️ **INFO** (blue): General information
- ✅ **SUCCESS** (green): Successful operations
- ⚠️ **WARNING** (yellow): Warning conditions
- ❌ **ERROR** (red): Error conditions
- 🚨 **CRITICAL** (magenta): Critical failures

### Environment-Specific Formatting

**Development Mode:**

- Rich colors and emojis
- Multi-line formatting for complex logs
- Pretty-printed JSON
- Verbose context information

**Production Mode:**

- Structured JSON only
- No colors or emojis
- Compact formatting
- Essential information only

## 💰 Cost Tracking

### Supported Services

| Service        | Operations        | Pricing Model            |
| -------------- | ----------------- | ------------------------ |
| **OpenRouter** | chat_completion   | Per token (input/output) |
| **Tavily**     | search            | Per search query         |
| **Replicate**  | prediction        | Per prediction run       |
| **Firestore**  | read/write/delete | Per document operation   |
| **Vertex AI**  | embedding/search  | Per operation/character  |

### Cost Thresholds

Configure flexible cost thresholds:

```python
# Per-request thresholds
cost_monitor.configure_threshold("expensive_request", 0.25, 0)

# Time-window thresholds
cost_monitor.configure_threshold("hourly_budget", 5.00, 60)
cost_monitor.configure_threshold("daily_budget", 50.00, 1440)

# Service-specific thresholds
cost_monitor.configure_threshold("openrouter_hourly", 3.00, 60, "openrouter")
```

### Cost Analytics

Get detailed cost breakdowns:

```python
analytics = cost_monitor.get_cost_analytics(hours=24)

print(f"Total Cost: ${analytics['total_cost_usd']:.4f}")
print(f"Service Breakdown: {analytics['service_breakdown']}")
print(f"Hourly Trend: {analytics['hourly_breakdown']}")
```

### Optimization Recommendations

AI-powered cost optimization:

```python
optimizer = create_optimization_analyzer(cost_tracker, logger)
analysis = optimizer.analyze_cost_patterns(hours=24)

for rec in analysis['recommendations']:
    print(f"{rec['priority']}: {rec['message']}")
    print(f"Suggestion: {rec['suggestion']}")
```

## 📊 Metrics Collection

### Prometheus Metrics

Comprehensive metrics for monitoring:

```python
# Cost metrics
api_cost_usd_total                 # Total API costs by service/operation
request_cost_usd                   # Cost distribution per request
cost_threshold_violations_total    # Number of threshold violations

# Performance metrics
api_request_duration_seconds       # API latency by service/operation
workflow_duration_seconds          # Workflow execution time
concurrent_requests_active         # Active concurrent requests

# LLM metrics
llm_tokens_total                   # Token usage by model/type
llm_requests_total                 # LLM requests by model/status
prompt_cache_hits_total           # Prompt cache effectiveness

# Database metrics
firestore_operations_total         # Firestore operations by collection
firestore_operation_duration_seconds # Firestore operation latency
cache_hit_rate_percent            # Cache hit rates

# System metrics
memory_usage_bytes                # Memory usage by type
active_sessions_total             # Number of active sessions
```

### Metrics Server

Start Prometheus metrics endpoint:

```bash
python -m monitoring.cli metrics-server --port 8001
curl http://localhost:8001/metrics
```

## 🎛️ Interactive Dashboard

### Features

- **Real-Time Updates**: Live data every 5 seconds
- **Cost Visualization**: Service breakdown, trends, alerts
- **Performance Monitoring**: Latency, throughput, error rates
- **Log Streaming**: Recent logs with syntax highlighting
- **Health Status**: System health indicators
- **Alert Management**: Visual alert notifications

### Dashboard Sections

1. **Header**: System status, uptime, request counters
2. **Cost Panel**: Real-time cost tracking and service breakdown
3. **Performance Panel**: Latency, error rates, resource usage
4. **Request Activity**: Request volume and trends
5. **System Health**: Overall health indicators
6. **Recent Logs**: Live log stream with filtering
7. **Alerts Panel**: Active alerts and recent violations

### Usage

```python
# Start dashboard programmatically
dashboard = create_dashboard(cost_monitor, metrics_collector, log_aggregator)
await dashboard.start_dashboard(update_interval=5)

# Or via CLI
python -m monitoring.cli dashboard --interval 5
```

## 🔍 Log Analysis

### Query Logs

Powerful log querying capabilities:

```python
from monitoring.log_aggregator import LogQuery

query = LogQuery(
    start_time=datetime.now() - timedelta(hours=12),
    level="ERROR",
    service="openrouter",
    contains_text="timeout",
    limit=50
)

results = log_aggregator.query_logs(query)
```

### Error Analysis

Analyze error patterns:

```python
error_analysis = log_aggregator.analyze_error_patterns(hours=24)

print(f"Total Errors: {error_analysis['total_errors']}")
print(f"Error Types: {error_analysis['error_types']}")
print(f"Error Services: {error_analysis['error_services']}")
```

### Workflow Performance

Analyze workflow execution:

```python
performance = log_aggregator.get_workflow_performance("image_processing", hours=24)

print(f"Executions: {performance['executions']}")
print(f"Avg Duration: {performance['avg_duration_ms']:.2f}ms")
print(f"Error Rate: {performance['error_rate']:.2%}")
```

## ⚙️ Configuration

### Logging Configuration

Configure via YAML (`config/logging.yaml`):

```yaml
logging:
  level: "DEBUG"
  environment: "development"

  colors:
    enabled: true
    console_only: true

  emojis:
    enabled: true
    selective: true

  outputs:
    console:
      enabled: true
      format: "aesthetic"
    file:
      enabled: true
      path: "logs/de_onderbuik.log"
      format: "json"
```

### Environment Variables

```bash
# Logging
export LOG_LEVEL=DEBUG
export LOG_ENVIRONMENT=development
export LOG_COLORS=true
export LOG_EMOJIS=true

# Monitoring
export METRICS_PORT=8001
export DASHBOARD_INTERVAL=5
export COST_ALERT_THRESHOLD=0.50
```

## 🧪 Testing and Examples

### Run the Demo

```bash
cd de_onderbuik_v2
python examples/monitoring_demo.py
```

This demonstrates:

- ✨ Aesthetic logging with colors and emojis
- 💰 Cost tracking across multiple services
- 🚨 Threshold alerts and violations
- 📊 Performance metrics collection
- 💡 Cost optimization recommendations
- 🎛️ Progress visualization

### Expected Output

```
🚀 Starting De Onderbuik v2 Monitoring Demonstration
============================================================

💰 Configured cost thresholds:
  - Per request: $0.05
  - Per minute: $0.20

📝 Demonstrating enhanced logging features...
✅ SUCCESS [12:34:56] System initialization completed successfully
📊 INFO [12:34:56] Performance metric recorded: startup_time = 2.5 seconds
🔒 WARNING [12:34:56] Security event: authentication_attempt
⚡ DEBUG [12:34:56] Cache hit: image_hash.get(img_abc123_hash)

🔄 Simulating API calls and LLM interactions...
🌐 INFO [12:34:57] API Call: openrouter.chat_completion
  Service: openrouter
  Duration: 1,245.32ms
  Cost: $0.0023
  ──────────────────────────────────────────────────

🤖 INFO [12:34:58] LLM Interaction: google/gemini-2.5-flash-lite
  Tokens: 1,250 (800 input, 450 output)
  Cost: $0.0034
  ──────────────────────────────────────────────────

[... more colorful logs ...]

🚨 Checking for cost threshold violations...
Found 2 cost threshold violations:
  - demo_minute_high: $0.2150 > $0.2000

📊 Generating cost analytics...
Cost Analytics (Last Hour):
  Total Cost: $0.1847
  Total Requests: 30
  Average per Request: $0.0062
  Service Breakdown:
    openrouter: $0.0892 (48.3%)
    tavily: $0.0445 (24.1%)
    replicate: $0.0310 (16.8%)
    firestore: $0.0200 (10.8%)

💡 Generating optimization recommendations...
Optimization Recommendations:
  1. 🟡 openrouter accounts for 48.3% of costs
     💡 Consider optimizing openrouter usage or exploring alternatives
  2. 🟢 Average openrouter cost per request: $0.0089
     💡 Review request patterns and consider caching or batching

✅ Demo Progress
┌─────────────────────────────────────┐
│ ✅ Initialize monitoring system     │
│ ✅ Configure cost tracking          │
│ ✅ Simulate API calls               │
│ ✅ Analyze cost patterns            │
│ ✅ Generate recommendations         │
└─────────────────────────────────────┘

✅ Monitoring demonstration completed!
```

## 🔧 Integration

### With Existing Code

Replace existing logging:

```python
# Old way
import logging
logger = logging.getLogger(__name__)
logger.info("Processing request")

# New way
from utils.enhanced_logging import get_logger
logger = get_logger("my_service")
logger.log_structured("info", "user_action", {
    "message": "Processing request",
    "request_id": "req_123",
    "user_id": "user_456"
})
```

### With Cost Tracking

Integrate cost tracking:

```python
# Track API costs
cost_tracker.track_openrouter_usage(
    model=model,
    input_tokens=input_tokens,
    output_tokens=output_tokens,
    prompt=prompt,
    response=response,
    request_id=request_id
)

# Log with cost information
logger.log_llm_interaction(
    model=model,
    prompt=prompt,
    response=response,
    input_tokens=input_tokens,
    output_tokens=output_tokens,
    cost_usd=total_cost,
    request_id=request_id
)
```

### With Metrics

Record performance metrics:

```python
from monitoring.metrics import time_operation, record_cost

# Time operations
with time_operation("openrouter", "chat_completion"):
    response = await openrouter_client.chat_completion(...)

# Record costs
record_cost("openrouter", "chat_completion", 0.0025, "req_123")
```

## 📈 Production Deployment

### Railway Configuration

Add to `railway.toml`:

```toml
[build]
builder = "DOCKERFILE"

[deploy]
startCommand = "python -m monitoring.cli metrics-server --port $PORT"

[[services]]
name = "monitoring"
source = "."

[services.monitoring.variables]
LOG_LEVEL = "INFO"
LOG_ENVIRONMENT = "production"
LOG_COLORS = "false"
LOG_EMOJIS = "false"
METRICS_PORT = "$PORT"
```

### Environment Variables

```bash
# Production settings
LOG_LEVEL=INFO
LOG_ENVIRONMENT=production
LOG_COLORS=false
LOG_EMOJIS=false

# Monitoring
METRICS_PORT=8001
COST_ALERT_WEBHOOK_URL=https://hooks.slack.com/...
DASHBOARD_UPDATE_INTERVAL=10

# Cost thresholds
COST_THRESHOLD_REQUEST=1.00
COST_THRESHOLD_HOURLY=25.00
COST_THRESHOLD_DAILY=200.00
```

### Health Checks

```bash
# Health check endpoint
curl http://localhost:8001/health

# Metrics endpoint
curl http://localhost:8001/metrics

# CLI health check
python -m monitoring.cli system-health --hours 24
```

## 🤝 Contributing

When adding new monitoring features:

1. **Follow the aesthetic logging patterns**
2. **Add appropriate emojis and colors**
3. **Include cost tracking for new services**
4. **Add Prometheus metrics**
5. **Update the dashboard if needed**
6. **Add CLI commands for new features**
7. **Include examples and tests**

## 📚 Next Steps

Phase 7 provides comprehensive monitoring foundation. Next phases can build on this with:

- **Advanced Analytics**: Machine learning for anomaly detection
- **Alerting Integration**: Slack, Discord, email notifications
- **Custom Dashboards**: Service-specific monitoring views
- **Performance Optimization**: Automated performance tuning
- **Distributed Tracing**: Request tracing across services
- **Log Shipping**: ELK stack or similar for production

The monitoring system is designed to be extensible and production-ready, providing the observability needed for a robust event intelligence platform.
