"""
Composition-root wiring for enrichment pipeline stages.

Purpose:
    Factory functions that build fully-wired stage processors.
    Keeps dependency assembly out of stage classes so they can
    focus on orchestration logic.

Usage:
    from local_pulse.pipeline.enrichment.wiring import (
        build_pre_enrichment_processor,
        build_deep_enrichment_processor,
        build_copywriter_stage_adapter,
    )

    pre = build_pre_enrichment_processor(db_pool, config)
    deep = build_deep_enrichment_processor(db_pool, config)
    copywriter = build_copywriter_stage_adapter(db_pool, config)
"""

from local_pulse.pipeline.enrichment.wiring.deep_enrichment_wiring import (
    build_deep_enrichment_processor,
)
from local_pulse.pipeline.enrichment.wiring.pre_enrichment_wiring import (
    build_pre_enrichment_processor,
)

__all__ = [
    "build_deep_enrichment_processor",
    "build_pre_enrichment_processor",
]
