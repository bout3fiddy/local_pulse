"""Model service deploy artifacts should enforce CPU-only optimized setup."""

from pathlib import Path


def test_model_service_requirements_use_cpu_only_torch_on_linux() -> None:
    requirements = Path("apps/model_service/requirements.txt").read_text()

    assert "download.pytorch.org/whl/cpu" in requirements
    assert 'torch==2.10.0+cpu; platform_system == "Linux"' in requirements
    assert 'torchvision==0.25.0+cpu; platform_system == "Linux"' in requirements


def test_model_service_dockerfile_prefetches_model_weights() -> None:
    dockerfile = Path("infra/deploy/dockerfiles/Dockerfile.model_service").read_text()

    assert "MobileNet_V3_Large_Weights.IMAGENET1K_V1" in dockerfile
    assert "TORCH_HOME=/opt/model-cache/torch" in dockerfile
    assert "COPY --from=builder /opt/model-cache /opt/model-cache" in dockerfile


def test_model_service_runtime_libs_are_runtime_only() -> None:
    dockerfile = Path("infra/deploy/dockerfiles/Dockerfile.model_service").read_text()

    assert "libxrender1" in dockerfile
    assert "libxrender-dev" not in dockerfile
    assert "libzbar0" not in dockerfile


def test_model_service_build_uses_registry_cache() -> None:
    deploy_script = Path("infra/deploy/scripts/model_service.sh").read_text()

    assert "buildcache" in deploy_script
    assert "--cache-from=type=registry" in deploy_script
    assert "--cache-to=type=registry" in deploy_script
