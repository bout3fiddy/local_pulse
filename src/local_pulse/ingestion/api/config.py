"""
Ingestion Configuration

Purpose:
    Configuration dataclasses for ingestion pipeline components.

@summary: Configuration for ingestion services
"""

from dataclasses import dataclass, field

from local_pulse.shared.settings import DEFAULT_MULTIMODAL_MODEL, settings


@dataclass
class CombinedConfig:
    """
    Configuration for CombinedProcessor (Stage 1 ingestion).

    Uses field(default_factory=...) to defer settings evaluation until
    instantiation time, ensuring environment overrides are loaded before use.
    """

    vision_model: str = field(
        default_factory=lambda: settings.multimodal_model or DEFAULT_MULTIMODAL_MODEL
    )
