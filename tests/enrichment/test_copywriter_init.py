"""Tests for copywriter package lazy exports."""

import pytest

import local_pulse.pipeline.enrichment.copywriter as copywriter_module
from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import (
    CopywriterAgent,
    write_event_copy,
)


def test_copywriter_module_lazy_getattr_exports() -> None:
    assert copywriter_module.CopywriterAgent is CopywriterAgent
    assert copywriter_module.write_event_copy is write_event_copy


def test_copywriter_module_dir_includes_public_exports() -> None:
    names = dir(copywriter_module)

    assert "CopywriterAgent" in names
    assert "write_event_copy" in names


def test_copywriter_module_getattr_raises_for_unknown_symbol() -> None:
    with pytest.raises(AttributeError):
        getattr(copywriter_module, "does_not_exist")
