"""
Model Service - Heavy ML Processing

Dedicated service for embedding extraction using MobileNetV3 Large.
Separated from ingestion to allow independent scaling and faster deploys.

Endpoints:
    POST /embed - Extract embedding and find similar posters
    GET /health - Health check
"""

__version__ = "1.0.0"
