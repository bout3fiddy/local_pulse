"""Ensure enrichment Dockerfile installs requirements with pgvector."""

from pathlib import Path


def test_enrichment_dockerfile_installs_requirements() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()
    assert "requirements.txt" in dockerfile
    assert "-r requirements.txt" in dockerfile
    assert "WORKDIR /app" in dockerfile
    assert "useradd --create-home --shell /bin/bash --uid 1000 appuser" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile
    assert "COPY platform/database/postgres/migrations/ ./platform/database/postgres/migrations/" in dockerfile


def test_enrichment_requirements_include_pgvector() -> None:
    requirements = Path("services/enrichment-worker/requirements.txt").read_text()
    assert "pgvector" in requirements
    assert "pydantic-settings" in requirements
    assert "joserfc" in requirements
