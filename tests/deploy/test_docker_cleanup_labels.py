"""Deploy cleanup should only target labeled images."""

from pathlib import Path

DEPLOY_SCRIPTS = [
    "deploy/base.sh",
    "deploy/frontend.sh",
    "deploy/ingestion.sh",
    "deploy/enrichment.sh",
    "deploy/model_service.sh",
    "deploy/admin_analytics.sh",
]


def test_cleanup_prunes_only_labeled_images() -> None:
    config = Path("deploy/config.sh").read_text()
    assert "DOCKER_DEPLOY_LABEL" in config
    assert 'docker image prune -af --filter "label=${DOCKER_DEPLOY_LABEL}"' in config
    assert "docker rm -f" not in config


def test_deploy_builds_apply_deploy_label() -> None:
    for script in DEPLOY_SCRIPTS:
        text = Path(script).read_text()
        assert '--label "${DOCKER_DEPLOY_LABEL}"' in text
