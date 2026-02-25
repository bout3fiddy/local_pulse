"""Deploy cleanup should only target labeled images."""

from pathlib import Path

BUILD_SCRIPTS = [
    "platform/infra/deploy/scripts/base.sh",
    "platform/infra/deploy/scripts/frontend.sh",
    "platform/infra/deploy/scripts/enrichment.sh",
    "platform/infra/deploy/scripts/admin_analytics.sh",
]

WRAPPER_SCRIPTS = [
    "platform/infra/deploy/scripts/ingestion.sh",
    "platform/infra/deploy/scripts/mcp.sh",
]


def test_cleanup_prunes_only_labeled_images() -> None:
    config = Path("platform/infra/deploy/scripts/config.sh").read_text()
    assert "DOCKER_DEPLOY_LABEL" in config
    assert 'docker image prune -af --filter "label=${DOCKER_DEPLOY_LABEL}"' in config
    assert "docker rm -f" not in config


def test_deploy_builds_apply_deploy_label() -> None:
    for script in BUILD_SCRIPTS:
        text = Path(script).read_text()
        assert '--label "${DOCKER_DEPLOY_LABEL}"' in text


def test_consolidated_wrapper_scripts_delegate_to_frontend() -> None:
    for script in WRAPPER_SCRIPTS:
        text = Path(script).read_text()
        assert 'exec "${SCRIPT_DIR}/frontend.sh"' in text
