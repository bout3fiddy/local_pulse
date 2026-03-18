"""Pipeline stage identifiers for the enrichment workflow."""

from enum import Enum


class PipelineStage(Enum):
    """Pipeline stage identifiers."""

    VISION_ANALYSIS = "vision_analysis"
    ENTITY_ENRICHMENT = "entity_enrichment"
    COPYWRITING = "copywriting"
