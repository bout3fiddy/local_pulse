"""
API Module - RESTful Endpoints with Observability

Purpose:
    Provide HTTP API endpoints for the De Onderbuik v4 system with
    comprehensive observability, resilience patterns, and horizontal
    scalability support.

Critical Components:
    - critical_path.py: Minimal viable system without LLMs
    - stateless_api.py: Full implementation with all features
    - observability_middleware.py: Request tracking and metrics

Navigation Guide:
    1. Start with critical_path.py for understanding the flow
    2. Review observability_middleware.py for cross-cutting concerns
    3. Examine stateless_api.py for production implementation

Design Decisions:
    - FastAPI for async support and automatic OpenAPI docs
    - Correlation IDs on every request for tracing
    - Prometheus metrics for monitoring
    - Health endpoints for orchestrator integration
    - Stateless design for horizontal scaling

Dependencies:
    - Framework: FastAPI, uvicorn
    - Monitoring: prometheus-client
    - Core: All core modules

Example Usage:
    # Development - critical path only
    from de_onderbuik_v4.api.critical_path import app
    uvicorn.run(app, host="0.0.0.0", port=8000)
    
    # Production - full features
    from de_onderbuik_v4.api.stateless_api import create_app
    app = create_app(redis_config, project_id)
    uvicorn.run(app, host="0.0.0.0", port=8000, workers=4)

Performance Notes:
    - Target: 100 req/s per instance
    - P50 latency: <100ms (cached), <500ms (uncached)
    - P99 latency: <2s for complex queries
    - Memory: ~50MB per worker
"""
