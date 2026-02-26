"""Guardrails for lean frontend runtime release wiring."""

from pathlib import Path


def test_cloudbuild_uses_unified_frontend_matrix() -> None:
    cloudbuild = Path("platform/infra/deploy/cloudbuild.yaml").read_text()

    assert "build-frontend" in cloudbuild
    assert "build-mcp" not in cloudbuild
    assert "build-ingestion" not in cloudbuild
    assert "Dockerfile.frontend" in cloudbuild


def test_release_core_uses_explicit_service_keys_only() -> None:
    release_core = Path("platform/infra/scripts/lib/release-core.sh").read_text()

    assert "if want_service frontend; then do_frontend=1; fi" in release_core
    assert "do_frontend=1" in release_core
    assert "service_image_overrides_written" in release_core
    assert 'if [ "${SKIP_TOFU}" = "0" ] && [ "${service_image_overrides_written}" = "0" ]; then' in release_core
    assert "NOOP_DEPLOY_CHECK" in release_core
    assert "--force-deploy" in release_core
    assert "Skipping frontend deploy: image and runtime config already match." in release_core
    assert "ingestion/mcp are consolidated into frontend runtime" not in release_core
    assert "if want_service frontend || want_service ingestion || want_service mcp" not in release_core


def test_changed_service_detection_stays_lean_without_legacy_deploy_assets() -> None:
    detector = Path("platform/infra/scripts/detect_changed_services.sh").read_text()

    assert "Dockerfile.ingestion" not in detector
    assert "Dockerfile.mcp" not in detector
    assert "deploy/scripts/ingestion.sh" not in detector
    assert "deploy/scripts/mcp.sh" not in detector
    assert "src/local_pulse/ingestion/*" in detector
    assert "src/local_pulse/mcp/*" in detector
    assert "libs/web/design-system/*" in detector
    assert "services/public-runtime/*" in detector
    assert "services/enrichment-worker/*" in detector
    assert "src/local_pulse/shared/*" in detector
    assert "do_enrichment=1\n      do_admin=1" in detector
    assert "platform/infra/deploy/cloudbuild.yaml" in detector
    assert "platform/infra/scripts/lib/release-core.sh" in detector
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


def test_cloudbuild_submit_uses_dedicated_lean_ignore_file() -> None:
    build_script = Path("platform/infra/scripts/cloudbuild_build.sh").read_text()
    ignore_file = Path("platform/infra/deploy/cloudbuild.gcloudignore").read_text()

    assert '--ignore-file "${IGNORE_FILE}"' in build_script
    assert "Cloud Build source: git archive (HEAD)" in build_script
    assert "ALLOW_DIRTY_RELEASE_SOURCE" in build_script
    assert "services/public-runtime/node_modules/" in ignore_file
    assert "platform/infra/environments/staging/.terraform/" in ignore_file
    assert "platform/infra/environments/prod/.terraform/" in ignore_file


def test_enrichment_and_admin_images_include_local_pulse_source_tree() -> None:
    enrichment_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()
    admin_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.admin_analytics").read_text()

    assert "COPY src/local_pulse/ ./src/local_pulse/" in enrichment_dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in admin_dockerfile
    assert "COPY libs/web/design-system/ ../../libs/web/design-system/" in admin_dockerfile


def test_legacy_ingestion_and_mcp_dockerfiles_are_removed() -> None:
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.ingestion").exists()
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.mcp").exists()
