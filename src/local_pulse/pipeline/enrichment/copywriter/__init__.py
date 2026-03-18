"""
Copywriter Agent Module

Transforms context documents into structured event copy
that populates frontend fields directly.

Components:
    - CopywriterAgent: Main copywriter service
    - write_event_copy: Convenience function for copywriting
"""

__all__ = ["CopywriterAgent", "write_event_copy"]


def __getattr__(name: str):
    """Lazy-import copywriter entry points to avoid circular imports."""
    if name in __all__:
        from local_pulse.pipeline.enrichment.copywriter.copywriter_agent import (
            CopywriterAgent,
            write_event_copy,
        )

        return CopywriterAgent if name == "CopywriterAgent" else write_event_copy
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(list(globals().keys()) + __all__)
