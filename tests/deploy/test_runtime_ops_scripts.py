"""Guardrails for legacy ops scripts in unified runtime topology."""

from pathlib import Path


def test_legacy_imperative_scripts_fail_fast() -> None:
    scripts = [
        "platform/infra/deploy/scripts/create-lb.sh",
        "platform/infra/deploy/scripts/setup-pubsub.sh",
        "platform/infra/deploy/scripts/setup-service-accounts.sh",
        "platform/infra/deploy/scripts/admin_domain.sh",
    ]

    for script_path in scripts:
        script = Path(script_path).read_text()
        assert "Deprecated: imperative" in script
        assert "./platform/infra/scripts/tf.sh <prod|staging> apply" in script


def test_stream_script_tracks_canonical_services_only() -> None:
    script = Path("platform/infra/deploy/scripts/stream.sh").read_text()

    assert "${FRONTEND_SERVICE}|FRONT|" in script
    assert "${ENRICHMENT_SERVICE}|ENRICH|" in script
    assert "${ADMIN_ANALYTICS_SERVICE}|ADMIN|" in script
    assert "INGESTION_SERVICE" not in script
    assert "MCP_SERVICE" not in script


def test_tf_wrapper_fmt_targets_platform_infra_root() -> None:
    script = Path("platform/infra/scripts/tf.sh").read_text()

    assert "-chdir=platform/infra fmt -recursive" in script


def test_staging_release_auto_skips_tofu_when_terraform_graph_is_unchanged() -> None:
    script = Path("platform/infra/scripts/lib/staging.sh").read_text()

    assert "--force-tofu" in script
    assert "infra_graph_changed_since_ref" in script
    assert "No Terraform graph changes detected since" in script


def test_staging_release_does_not_default_to_frontend_when_change_set_is_empty() -> None:
    script = Path("platform/infra/scripts/lib/staging.sh").read_text()

    assert "defaulting to frontend" not in script
    assert "No deployable service changes detected; nothing to release." in script
    assert "No deployable service changes detected; applying OpenTofu only." in script


def test_base_input_hash_uses_base_dockerfile_only() -> None:
    script = Path("platform/infra/scripts/compute_base_input_hash.sh").read_text()

    assert "platform/infra/deploy/dockerfiles/Dockerfile.base" in script
    assert "platform/infra/deploy/scripts/base.sh" not in script


def test_backend_examples_keep_legacy_remote_state_prefixes() -> None:
    prod_backend = Path("platform/infra/environments/prod/backend.hcl.example").read_text()
    staging_backend = Path("platform/infra/environments/staging/backend.hcl.example").read_text()

    assert 'prefix = "infra/prod"' in prod_backend
    assert 'prefix = "infra/staging"' in staging_backend
