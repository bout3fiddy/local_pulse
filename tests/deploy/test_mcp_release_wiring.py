"""Guardrails for consolidated frontend+ingestion+MCP release wiring."""

from pathlib import Path


def test_cloudbuild_uses_unified_frontend_matrix() -> None:
    cloudbuild = Path("platform/infra/deploy/cloudbuild.yaml").read_text()

    assert "build-frontend" in cloudbuild
    assert "build-mcp" not in cloudbuild
    assert "build-ingestion" not in cloudbuild
    assert "Dockerfile.frontend" in cloudbuild


def test_release_core_maps_legacy_service_flags_to_frontend() -> None:
    release_core = Path("platform/infra/scripts/lib/release-core.sh").read_text()

    assert "ingestion/mcp are consolidated into frontend runtime" in release_core
    assert "if want_service frontend || want_service ingestion || want_service mcp" in release_core
    assert "do_frontend=1" in release_core


def test_changed_service_detection_maps_ingestion_and_mcp_to_frontend() -> None:
    detector = Path("platform/infra/scripts/detect_changed_services.sh").read_text()

    assert "Dockerfile.ingestion" in detector
    assert "Dockerfile.mcp" in detector
    assert "libs/web/design-system/**" in detector
    assert "apps/frontend/**" in detector
    assert "services/enrichment-worker/**" in detector
    assert "src/local_pulse/shared/*" in detector
    assert "do_enrichment=1\n      do_admin=1" in detector
    assert "out+=(frontend)" in detector
    assert "out+=(admin)" in detector
    assert "out+=(ingestion)" not in detector
    assert "out+=(mcp)" not in detector


def test_mcp_requirements_include_frontend_sanitizer_dependencies() -> None:
    requirements = Path("src/local_pulse/mcp/requirements.txt").read_text()

    assert "bleach" in requirements
    assert "tinycss2" in requirements
    assert "google-cloud-pubsub" in requirements


def test_frontend_deploy_sets_unified_runtime_flags_and_secrets() -> None:
    frontend_deploy = Path("platform/infra/deploy/scripts/frontend.sh").read_text()

    assert "UNIFIED_PUBLIC_RUNTIME=true" in frontend_deploy
    assert "OPENROUTER_API_KEY" in frontend_deploy
    assert "SUPABASE_STORAGE_BUCKET=${SUPABASE_STORAGE_BUCKET}" in frontend_deploy


def test_frontend_image_includes_ingestion_and_mcp_packages() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.frontend").read_text()

    assert "COPY libs/web/design-system/ ../../libs/web/design-system/" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile


def test_enrichment_and_admin_images_include_local_pulse_shim() -> None:
    enrichment_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()
    admin_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.admin_analytics").read_text()

    assert "COPY local_pulse/__init__.py ./local_pulse/__init__.py" in enrichment_dockerfile
    assert "COPY local_pulse/__init__.py ./local_pulse/__init__.py" in admin_dockerfile
    assert "COPY libs/web/design-system/ ../../libs/web/design-system/" in admin_dockerfile
