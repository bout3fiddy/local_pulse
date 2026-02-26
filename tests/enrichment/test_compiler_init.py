"""Tests for compiler package lazy exports."""

import pytest

import local_pulse.pipeline.enrichment.compiler as compiler_module
from local_pulse.pipeline.enrichment.compiler.pulse_compiler import (
    PulseScriptCompiler,
    compile_context_document,
)


def test_compiler_module_lazy_getattr_exports() -> None:
    assert compiler_module.PulseScriptCompiler is PulseScriptCompiler
    assert compiler_module.compile_context_document is compile_context_document


def test_compiler_module_dir_includes_public_exports() -> None:
    names = dir(compiler_module)

    assert "PulseScriptCompiler" in names
    assert "compile_context_document" in names


def test_compiler_module_getattr_raises_for_unknown_symbol() -> None:
    with pytest.raises(AttributeError):
        getattr(compiler_module, "does_not_exist")
