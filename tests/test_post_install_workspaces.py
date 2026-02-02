from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_post_install_module() -> object:
    repo_root = Path(__file__).resolve().parents[1]
    module_path = repo_root / ".devcontainer" / "post_install.py"
    spec = importlib.util.spec_from_file_location("local_pulse_post_install", module_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_read_workspaces_from_pnpm_strips_inline_comments(tmp_path: Path) -> None:
    module = _load_post_install_module()
    pnpm_workspace = tmp_path / "pnpm-workspace.yaml"
    pnpm_workspace.write_text(
        "\n".join(
            [
                "packages:",
                '  - "apps/*"  # comment',
                "  - 'libs/*'#comment",
                "  - tools/*",
                "",
            ]
        ),
        encoding="utf-8",
    )
    patterns = module._read_workspaces_from_pnpm(pnpm_workspace)
    assert patterns == ["apps/*", "libs/*", "tools/*"]


def test_read_workspaces_from_pnpm_parses_inline_packages_list(tmp_path: Path) -> None:
    module = _load_post_install_module()
    pnpm_workspace = tmp_path / "pnpm-workspace.yaml"
    pnpm_workspace.write_text(
        'packages: ["apps/*", "libs/*"]  # trailing comment\n',
        encoding="utf-8",
    )
    patterns = module._read_workspaces_from_pnpm(pnpm_workspace)
    assert patterns == ["apps/*", "libs/*"]
