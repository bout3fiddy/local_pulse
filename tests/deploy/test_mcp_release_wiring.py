"""Guardrails for MCP infra/release wiring."""

from pathlib import Path


def test_cloudbuild_includes_mcp_build_step() -> None:
    cloudbuild = Path("infra/deploy/cloudbuild.yaml").read_text()

    assert "build-mcp" in cloudbuild
    assert "mcp-service:${_IMAGE_TAG}" in cloudbuild
    assert "Dockerfile.mcp" in cloudbuild


def test_release_core_routes_mcp_through_preflight_and_deploy() -> None:
    release_core = Path("infra/scripts/lib/release-core.sh").read_text()

    assert "do_mcp" in release_core
    assert "--mcp-service" in release_core
    assert "MCP_SERVICE" in release_core


def test_changed_service_detection_emits_mcp() -> None:
    detector = Path("infra/scripts/detect_changed_services.sh").read_text()

    assert "Dockerfile.mcp" in detector
    assert "do_mcp" in detector
    assert "out+=(mcp)" in detector


def test_mcp_requirements_include_frontend_sanitizer_dependencies() -> None:
    requirements = Path("apps/mcp/requirements.txt").read_text()

    assert "bleach" in requirements
    assert "tinycss2" in requirements
    assert "google-cloud-pubsub" in requirements


def test_mcp_release_defaults_keep_warm_instance_outside_staging() -> None:
    config = Path("infra/deploy/scripts/config.sh").read_text()
    release_core = Path("infra/scripts/lib/release-core.sh").read_text()

    assert 'if [ -z "${MCP_MIN_INSTANCES:-}" ]; then' in config
    assert 'if [ "${DEPLOY_ENVIRONMENT:-}" = "staging" ]; then' in config
    assert 'export MCP_MIN_INSTANCES="1"' in config

    assert "MCP_MIN_INSTANCE_COUNT" in release_core
    assert 'export MCP_MIN_INSTANCES="${MCP_MIN_INSTANCES:-${MCP_MIN_INSTANCE_COUNT}}"' in release_core


def test_frontend_image_includes_mcp_package_for_token_routes() -> None:
    dockerfile = Path("infra/deploy/dockerfiles/Dockerfile.frontend").read_text()

    assert "COPY apps/mcp/ ./apps/mcp/" in dockerfile
