"""Guardrails for legacy ops scripts in unified runtime topology."""

from pathlib import Path


def test_setup_service_accounts_grants_frontend_runtime_permissions() -> None:
    script = Path("platform/infra/deploy/scripts/setup-service-accounts.sh").read_text()

    assert 'grant_role "$FRONTEND_EMAIL" "roles/storage.objectCreator"' in script
    assert 'grant_role "$FRONTEND_EMAIL" "roles/pubsub.publisher"' in script
    assert '--member="serviceAccount:${FRONTEND_EMAIL}"' in script


def test_stream_script_deduplicates_aliased_service_logs() -> None:
    script = Path("platform/infra/deploy/scripts/stream.sh").read_text()

    assert "declare -A streamed_services=()" in script
    assert 'if [ -n "${streamed_services[$service]:-}" ]; then' in script
    assert 'streamed_services["$service"]=1' in script


def test_tf_wrapper_fmt_targets_platform_infra_root() -> None:
    script = Path("platform/infra/scripts/tf.sh").read_text()

    assert "-chdir=platform/infra fmt -recursive" in script


def test_backend_examples_keep_legacy_remote_state_prefixes() -> None:
    prod_backend = Path("platform/infra/environments/prod/backend.hcl.example").read_text()
    staging_backend = Path("platform/infra/environments/staging/backend.hcl.example").read_text()

    assert 'prefix = "infra/prod"' in prod_backend
    assert 'prefix = "infra/staging"' in staging_backend
