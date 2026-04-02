"""Pipeline stage identifiers for the enrichment workflow."""

from enum import Enum


class PipelineStage(Enum):
    """Pipeline stage identifiers."""

    ORGANIZER_AGENT_ANALYSIS = "organizer_agent_analysis"
    ENTITY_ENRICHMENT = "entity_enrichment"
    COPYWRITING = "copywriting"
