"""Ensure enrichment Dockerfile installs requirements with pgvector."""

from pathlib import Path


def test_enrichment_dockerfile_installs_requirements() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()
    assert "requirements.txt" in dockerfile
    assert "-r requirements.txt" in dockerfile
    assert "COPY apps/__init__.py ./apps/__init__.py" in dockerfile
    assert "COPY local_pulse/__init__.py ./local_pulse/__init__.py" in dockerfile
    assert "COPY services/enrichment-worker/ ./services/enrichment-worker/" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile


def test_enrichment_requirements_include_pgvector() -> None:
    requirements = Path("services/enrichment-worker/requirements.txt").read_text()
    assert "pgvector" in requirements
