"""Guardrails for Railway runtime release wiring."""

from pathlib import Path


def test_railway_config_declares_runtime_service_defaults() -> None:
    railway_config = Path("railway.toml").read_text()

    assert 'builder = "DOCKERFILE"' in railway_config
    assert 'healthcheckPath = "/health"' in railway_config
    assert "frontend" in railway_config
    assert "enrichment-worker" in railway_config
    assert "queue-worker" in railway_config


def test_removed_cloudbuild_and_legacy_release_assets_do_not_exist() -> None:
    removed_paths = (
        "platform/infra/deploy/cloudbuild.yaml",
        "platform/infra/deploy/cloudbuild.gcloudignore",
        "platform/infra/deploy/scripts/base.sh",
        "platform/infra/deploy/scripts/config.sh",
        "platform/infra/deploy/scripts/enrichment.sh",
        "platform/infra/deploy/scripts/frontend.sh",
        "platform/infra/deploy/scripts/gcp.sh",
        "platform/infra/deploy/scripts/preflight.sh",
        "platform/infra/scripts/cloudbuild_build.sh",
        "platform/infra/scripts/lib/promote.sh",
        "platform/infra/scripts/lib/release-core.sh",
        "platform/infra/scripts/lib/staging-lifecycle.sh",
        "platform/infra/scripts/lib/staging.sh",
        "platform/infra/scripts/tf.sh",
    )

    for path in removed_paths:
        assert not Path(path).exists()


def test_changed_service_detection_tracks_current_runtime_surfaces_only() -> None:
    detector = Path("platform/infra/scripts/detect_changed_services.sh").read_text()

    assert "Dockerfile.ingestion" not in detector
    assert "Dockerfile.mcp" not in detector
    assert "deploy/scripts/base.sh" not in detector
    assert "deploy/scripts/config.sh" not in detector
    assert "deploy/scripts/enrichment.sh" not in detector
    assert "deploy/scripts/frontend.sh" not in detector
    assert "deploy/scripts/gcp.sh" not in detector
    assert "deploy/scripts/ingestion.sh" not in detector
    assert "deploy/scripts/mcp.sh" not in detector
    assert "deploy/scripts/preflight.sh" not in detector
    assert "cloudbuild.yaml" not in detector
    assert "cloudbuild_build.sh" not in detector
    assert "release-core.sh" not in detector
    assert "staging-lifecycle.sh" not in detector
    assert "staging.sh" not in detector
    assert "promote.sh" not in detector
    assert "tf.sh" not in detector
    assert "railway.toml" in detector
    assert "src/local_pulse/ingestion/*" in detector
    assert "src/local_pulse/mcp/*" in detector
    assert "libs/web/design-system/*" in detector
    assert "services/public-runtime/*" in detector
    assert "services/enrichment-worker/*" in detector
    assert "src/local_pulse/public_runtime/*" in detector
    assert "src/local_pulse/enrichment_worker/*" in detector
    assert "src/local_pulse/shared/*" in detector
    assert "src/local_pulse/pipeline/*" in detector
    assert "src/local_pulse/integrations/*" in detector
    assert "do_enrichment=1" in detector
    assert "out+=(frontend)" in detector
    assert "out+=(enrichment)" in detector
    assert "out+=(ingestion)" not in detector
    assert "out+=(mcp)" not in detector


def test_mcp_requirements_include_frontend_sanitizer_dependencies() -> None:
    requirements = Path("src/local_pulse/mcp/requirements.txt").read_text()

    assert "bleach" in requirements
    assert "tinycss2" in requirements


def test_frontend_image_includes_ingestion_and_mcp_packages() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.frontend").read_text()

    assert "COPY libs/web/design-system/ ../../libs/web/design-system/" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile


def test_enrichment_image_includes_local_pulse_source_tree() -> None:
    enrichment_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()

    assert "COPY src/local_pulse/ ./src/local_pulse/" in enrichment_dockerfile


def test_legacy_ingestion_and_mcp_dockerfiles_are_removed() -> None:
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.ingestion").exists()
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.mcp").exists()
