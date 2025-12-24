"""
Pulse Script Compiler Module

Transforms context documents into structured Pulse Script markdown
that renders as rich frontend components.

Components:
    - PulseScriptCompiler: Main compiler service
    - compile_context_document: Convenience function for compilation
"""

from apps.enrichment.compiler.pulse_compiler import PulseScriptCompiler, compile_context_document

__all__ = ["PulseScriptCompiler", "compile_context_document"]
