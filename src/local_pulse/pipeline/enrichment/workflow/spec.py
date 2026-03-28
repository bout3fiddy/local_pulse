"""Target-spec contract for planner and runtime decisions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from local_pulse.pipeline.enrichment.constants import ENRICHMENT_VERSION
from local_pulse.pipeline.enrichment.services.vision_storage import PROMPT_VERSION

DEFAULT_BRANCH_KEY = "default"


@dataclass(frozen=True)
class TargetSpec:
    """Concrete semantic contract for a lineage execution."""

    branch_key: str = DEFAULT_BRANCH_KEY
    source_snapshot_revision: str = "source_snapshot_v1"
    ingestion_contract_revision: str = "ingestion_contract_v1"
    scraper_revision: str = "scrape_bundle_v1"
    scraper_schema_revision: str = "scrape_schema_v1"
    scraper_model: str | None = None
    vision_prompt_revision: str = PROMPT_VERSION
    vision_model_contract: str = "vision_model_contract_v1"
    moderation_policy_revision: str = "moderation_policy_v1"
    event_extraction_revision: str = "event_extraction_v1"
    date_parser_revision: str = "date_parser_v1"
    context_builder_revision: str = "context_builder_v1"
    venue_resolution_revision: str = "venue_resolution_v1"
    pre_enrichment_bundle_revision: str = "pre_enrichment_bundle_v1"
    entity_ranker_revision: str = ENRICHMENT_VERSION
    title_filter_revision: str = "entity_title_filter_v1"
    provider_matcher_revision: str = "provider_matcher_v1"
    provider_scorer_revision: str = "provider_scorer_v1"
    entity_validator_revision: str = "entity_validator_v1"
    entity_merge_revision: str = "entity_merge_v1"
    entity_set_revision: str = "entity_set_v1"
    copywriter_prompt_revision: str = "structured_copywriter_v1"
    copywriter_schema_revision: str = "structured_copywriter_schema_v1"
    publication_mapping_revision: str = "publication_mapping_v1"
    provider_contracts: dict[str, str] = field(default_factory=dict)
    cache_policy: dict[str, Any] = field(default_factory=dict)
    semantic_config: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "branch_key": self.branch_key,
            "source_snapshot_revision": self.source_snapshot_revision,
            "ingestion_contract_revision": self.ingestion_contract_revision,
            "scraper_revision": self.scraper_revision,
            "scraper_schema_revision": self.scraper_schema_revision,
            "scraper_model": self.scraper_model,
            "vision_prompt_revision": self.vision_prompt_revision,
            "vision_model_contract": self.vision_model_contract,
            "moderation_policy_revision": self.moderation_policy_revision,
            "event_extraction_revision": self.event_extraction_revision,
            "date_parser_revision": self.date_parser_revision,
            "context_builder_revision": self.context_builder_revision,
            "venue_resolution_revision": self.venue_resolution_revision,
            "pre_enrichment_bundle_revision": self.pre_enrichment_bundle_revision,
            "entity_ranker_revision": self.entity_ranker_revision,
            "title_filter_revision": self.title_filter_revision,
            "provider_matcher_revision": self.provider_matcher_revision,
            "provider_scorer_revision": self.provider_scorer_revision,
            "entity_validator_revision": self.entity_validator_revision,
            "entity_merge_revision": self.entity_merge_revision,
            "entity_set_revision": self.entity_set_revision,
            "copywriter_prompt_revision": self.copywriter_prompt_revision,
            "copywriter_schema_revision": self.copywriter_schema_revision,
            "publication_mapping_revision": self.publication_mapping_revision,
            "provider_contracts": dict(sorted(self.provider_contracts.items())),
            "cache_policy": self.cache_policy,
            "semantic_config": self.semantic_config,
        }

    def semantic_subset(self, *keys: str) -> dict[str, Any]:
        data = self.as_dict()
        return {key: data[key] for key in keys if key in data}


def build_default_target_spec(*, scraper_model: str | None = None) -> TargetSpec:
    """Build the default semantic contract used by the live runtime."""

    return TargetSpec(scraper_model=scraper_model)
