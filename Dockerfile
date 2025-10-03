# Multi-stage optimized Dockerfile for Local Pulse Ingestion API
# Adapted from feat/faster_deployment (proven to work on Railway)

# ====================================================================================
# STAGE 1: Builder - Full Python environment for dependency installation
# ====================================================================================
FROM python:3.11-slim as builder

# Set environment variables for optimal build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_CACHE_DIR=/tmp/poetry_cache \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies needed for building Python packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir poetry

# Set work directory
WORKDIR /app

# Copy poetry configuration files first for better layer caching
COPY pyproject.toml poetry.lock ./

# Install Python dependencies
RUN poetry install --without dev --no-root --no-cache \
    && rm -rf $POETRY_CACHE_DIR

# Copy application source code
COPY . .

# ====================================================================================
# STAGE 2: Runtime - Optimized slim Python runtime
# ====================================================================================
FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies (for OpenCV if needed later)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy Python packages and binaries from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY --from=builder /app /app

# Create storage directory
RUN mkdir -p storage/posters/accepted

# Create a non-root user for security
RUN useradd --create-home --shell /bin/bash app \
    && chown -R app:app /app
USER app

# Expose port (Railway dynamically assigns PORT)
EXPOSE ${PORT:-8080}

# Health check using curl (Railway uses PORT env var)
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8080}/api/v1/health || exit 1

# Run the application using Railway's PORT variable (defaults to 8080 for local)
CMD python -m uvicorn apps.ingestion_api.main:app --host 0.0.0.0 --port ${PORT:-8080}

