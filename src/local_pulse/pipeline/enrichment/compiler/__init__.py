"""
Pulse Script Compiler Module

Transforms context documents into structured Pulse Script markdown
that renders as rich frontend components.

Components:
    - PulseScriptCompiler: Main compiler service
    - compile_context_document: Convenience function for compilation
"""

__all__ = ["PulseScriptCompiler", "compile_context_document"]


def __getattr__(name: str):
    """Lazy-import compiler entry points to avoid circular imports."""
    if name in __all__:
        from local_pulse.pipeline.enrichment.compiler.pulse_compiler import (
            PulseScriptCompiler,
            compile_context_document,
        )

        return PulseScriptCompiler if name == "PulseScriptCompiler" else compile_context_document
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(list(globals().keys()) + __all__)
