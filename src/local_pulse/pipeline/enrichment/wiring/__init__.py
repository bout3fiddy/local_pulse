"""
Composition-root wiring for enrichment pipeline stages.

Purpose:
    Factory functions that build fully-wired stage processors.
    Keeps dependency assembly out of stage classes so they can
    focus on orchestration logic.
"""

from local_pulse.pipeline.enrichment.wiring.pre_enrichment_wiring import (
    build_pre_enrichment_processor,
)

__all__ = [
    "build_pre_enrichment_processor",
]
