# Minimal working Dockerfile to bypass Railway infrastructure issues
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_CACHE_DIR=/tmp/poetry_cache

# Install minimal packages - using headless OpenCV to avoid OpenGL issues
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install poetry

# Set work directory
WORKDIR /app

# Copy poetry config and dependencies
COPY poetry.lock pyproject.toml ./

# Install dependencies
RUN poetry install --without dev --no-root && rm -rf $POETRY_CACHE_DIR

# Copy the rest of the application
COPY . .

# Create a non-root user
RUN useradd --create-home --shell /bin/bash app \
    && chown -R app:app /app
USER app

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Use Railway's standard approach - let Railway handle the PORT
CMD ["poetry", "run", "uvicorn", "local_pulse.app.main:app", "--host", "0.0.0.0", "--port", "8080"]