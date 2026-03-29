"""Guardrails for Railway runtime release wiring."""

import hashlib
from pathlib import Path

IMMUTABLE_APPLIED_MIGRATION_CHECKSUMS = {
    "00000000000001_schema.sql": "ddb3492216faf737d7b42bc8215e1b42e462c9a2cdde076464b38461f53135de",
    "20260102102538_add_search_telemetry.sql": "4ce4941ab8d53d6d099864f4fe5cda56cdeee4da52a4ae7982ea83d1f9a8a471",
    "20260105130000_add_consent_records.sql": "f23eaacfadb9ad6077c3f95794fc92d9fdf0a579d80dce090dd32352efa22271",
    "20260117183000_add_analytics_rollups.sql": "74f8ab6724c022b290d539478e909b5724c44e628b9dcc528b2ebbe782b0b443",
    "20260118190000_add_advanced_analytics_rollups.sql": "178c1740580cc90758a04cb09f8ab3ab5d783e919766bb7740624932f8aee9d8",
    "20260119140000_add_reliability_costs_acquisition_rollups.sql": "c65729de44a654d9cde0e2e84430f003f3effbab49a9be98ac2898e2e985ad82",
    "20260208200000_add_search_simple_and_trgm.sql": "17b67836d57a3e4b919b56e35e564ae5d91a7980382a92fd34c7097db5a21b14",
    "20260208203500_add_unaccent_search.sql": "0a68eec14362965cf0ad1c9ce5af7eea132f9a9a335f98c473eec9b016787385",
    "20260223143000_add_structured_dedupe_indexes.sql": "fdc7dc6ea22a236684eae5fea0ab091ce8fbb52e0757ba43a237e40a07ffc0a3",
    "20260305130000_add_user_identity_map.sql": "807b1da8fcd401956d4b44bb3fd5a50c1c087fd0215ce4ccd8bb87cc2f87517b",
}


def test_railway_config_declares_runtime_service_defaults() -> None:
    railway_config = Path("railway.toml").read_text()

    assert 'builder = "DOCKERFILE"' in railway_config
    assert 'restartPolicyType = "ON_FAILURE"' in railway_config
    assert "railway up --service queue-worker" in railway_config
    assert "railway up --service frontend" in railway_config
    assert "railway environment edit --service-config" in railway_config
    assert "frontend" in railway_config
    assert "queue-worker" in railway_config
    assert "railway up --service enrichment-worker" not in railway_config
    assert "healthcheckPath" not in railway_config


def test_infra_docs_describe_cli_rollout_and_rollback() -> None:
    infra_readme = Path("platform/infra/README.md").read_text()
    infra_agents = Path("platform/infra/AGENTS.md").read_text()

    assert "queue-worker" in infra_readme
    assert "frontend" in infra_readme
    assert "railway up --service queue-worker" in infra_readme
    assert "railway up --service frontend" in infra_readme
    assert "railway redeploy --service <service> --yes" in infra_readme
    assert "startup migrations" in infra_readme
    assert "not part of the production Railway topology" in infra_readme
    assert "railway environment edit --service-config" in infra_agents
    assert "detect_changed_services.sh --base-ref origin/main --railway-services" in infra_agents
    assert "git status --short" in infra_agents
    assert "merge to `main` does not trigger an in-repo release workflow" in infra_agents
    assert "queue-worker" in infra_agents
    assert "only service that applies startup migrations" in infra_agents
    assert "queue-worker,frontend" in infra_agents
    assert "queue-worker,enrichment-worker,frontend" not in infra_agents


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
    assert "platform/database/postgres/migrations/*" in detector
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
    assert "--railway-services" in detector
    assert "do_enrichment=1" in detector
    assert "queue-worker,frontend" in detector
    assert "out+=(queue-worker)" in detector
    assert "out+=(enrichment-worker)" not in detector
    assert "out+=(frontend)" in detector
    assert "out+=(enrichment)" in detector
    assert "out+=(ingestion)" not in detector
    assert "out+=(mcp)" not in detector


def test_mcp_requirements_include_frontend_sanitizer_dependencies() -> None:
    requirements = Path("src/local_pulse/mcp/requirements.txt").read_text()

    assert "bleach" in requirements
    assert "tinycss2" in requirements


def test_runtime_service_requirements_include_shared_auth_dependencies() -> None:
    frontend_requirements = Path("services/public-runtime/requirements.txt").read_text()
    enrichment_requirements = Path("services/enrichment-worker/requirements.txt").read_text()

    assert "joserfc" in frontend_requirements
    assert "joserfc" in enrichment_requirements
    assert "psycopg[binary]" in enrichment_requirements


def test_frontend_image_includes_ingestion_and_mcp_packages() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.frontend").read_text()

    assert "WORKDIR /app" in dockerfile
    assert "useradd --create-home --shell /bin/bash --uid 1000 appuser" in dockerfile
    assert "COPY libs/web/design-system/ ../../libs/web/design-system/" in dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in dockerfile


def test_frontend_image_derives_stable_build_id_from_frontend_inputs() -> None:
    dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.frontend").read_text()
    vite_config = Path("services/public-runtime/vite.config.ts").read_text()

    assert "ARG FRONTEND_BUILD_ID" in dockerfile
    assert 'find src public -type f -print0' in dockerfile
    assert 'find ../../libs/web/design-system -type f -print0' in dockerfile
    assert 'sha256sum | sha256sum' in dockerfile
    assert 'FRONTEND_BUILD_ID="${FRONTEND_BUILD_ID}" bun run build' in dockerfile
    assert "process.env.FRONTEND_BUILD_ID ??" in vite_config


def test_enrichment_image_includes_local_pulse_source_tree() -> None:
    enrichment_dockerfile = Path("platform/infra/deploy/dockerfiles/Dockerfile.enrichment").read_text()

    assert "WORKDIR /app" in enrichment_dockerfile
    assert "useradd --create-home --shell /bin/bash --uid 1000 appuser" in enrichment_dockerfile
    assert "COPY src/local_pulse/ ./src/local_pulse/" in enrichment_dockerfile
    assert "COPY platform/database/postgres/migrations/ ./platform/database/postgres/migrations/" in enrichment_dockerfile


def test_queue_consumer_entrypoint_exists() -> None:
    assert Path("src/local_pulse/enrichment_worker/queue_consumer.py").exists()


def test_legacy_ingestion_and_mcp_dockerfiles_are_removed() -> None:
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.ingestion").exists()
    assert not Path("platform/infra/deploy/dockerfiles/Dockerfile.mcp").exists()


def test_schema_bootstrap_matches_post_vector_baseline() -> None:
    bootstrap_schema = Path("platform/database/postgres/migrations/00000000000001_schema.sql").read_text()

    assert "CREATE SCHEMA IF NOT EXISTS extensions;" in bootstrap_schema
    assert 'CREATE EXTENSION IF NOT EXISTS "vector"' not in bootstrap_schema
    assert "sscd_embedding vector" not in bootstrap_schema
    assert "embedding_mobilenet vector" not in bootstrap_schema


def test_migrations_do_not_reference_supabase_storage_tables() -> None:
    search_telemetry_migration = Path(
        "platform/database/postgres/migrations/20260102102538_add_search_telemetry.sql"
    ).read_text()

    assert "storage.buckets" not in search_telemetry_migration
    assert "storage.objects" not in search_telemetry_migration
    assert "auth.uid()" not in search_telemetry_migration


def test_migrations_do_not_reference_supabase_auth_schema() -> None:
    migration_text = "\n".join(
        path.read_text() for path in Path("platform/database/postgres/migrations").glob("*.sql")
    )

    assert "REFERENCES auth.users" not in migration_text
    assert "auth.jwt()" not in migration_text
    assert "extensions.unaccent(" not in migration_text


def test_migrations_do_not_enable_legacy_rls() -> None:
    migration_text = "\n".join(
        path.read_text() for path in Path("platform/database/postgres/migrations").glob("*.sql")
    )

    assert "ALTER TABLE storage.objects ENABLE ROW LEVEL SECURITY" not in migration_text
    assert "ALTER TABLE storage.buckets ENABLE ROW LEVEL SECURITY" not in migration_text


def test_search_telemetry_migration_preserves_applied_rls_checksum() -> None:
    search_telemetry_migration = Path(
        "platform/database/postgres/migrations/20260102102538_add_search_telemetry.sql"
    ).read_text()

    assert "ALTER TABLE search_telemetry ENABLE ROW LEVEL SECURITY;" in search_telemetry_migration


def test_drop_migration_retires_legacy_telemetry_and_consent_tables() -> None:
    drop_migration = Path(
        "platform/database/postgres/migrations/20260312110000_drop_retired_telemetry_and_consent_tables.sql"
    ).read_text()

    assert "DROP TABLE IF EXISTS search_telemetry CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS consent_records CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS telemetry_rollup_daily CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS telemetry_rollup_top_queries_daily CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS telemetry_rollup_top_posters_weekly CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS telemetry_sync_state CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS ga_daily_acquisition CASCADE;" in drop_migration
    assert "DROP TABLE IF EXISTS ga_daily_geo_device CASCADE;" in drop_migration


def test_applied_migration_checksums_remain_immutable() -> None:
    migrations_dir = Path("platform/database/postgres/migrations")

    for filename, expected_checksum in IMMUTABLE_APPLIED_MIGRATION_CHECKSUMS.items():
        checksum = hashlib.sha256((migrations_dir / filename).read_bytes()).hexdigest()
        assert checksum == expected_checksum
