"""Ensure enrichment Dockerfile installs requirements with pgvector."""

from pathlib import Path


def test_enrichment_dockerfile_installs_requirements() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()
    assert "requirements.txt" in dockerfile
    assert "-r requirements.txt" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile


def test_enrichment_requirements_include_pgvector() -> None:
    requirements = Path("apps/enrichment/requirements.txt").read_text()
    assert "pgvector" in requirements
