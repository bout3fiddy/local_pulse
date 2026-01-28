"""JSON Schema for vision tool structured outputs (agentic gateway)."""

from __future__ import annotations

VISION_JSON_SCHEMA_NAME = "vision_result"

VISION_JSON_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "schema_version": {"type": ["string", "null"]},
        "vision_context": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "overall_theme": {"type": "string"},
                "event_type": {"type": "string"},
                "visual_style": {"type": "string"},
                "atmosphere_tags": {"type": "array", "items": {"type": "string"}},
                "audience_tags": {"type": "array", "items": {"type": "string"}},
                "notable_clues": {"type": "array", "items": {"type": "string"}},
                "genre_hints": {"type": "array", "items": {"type": "string"}},
                "movement_tags": {"type": "array", "items": {"type": "string"}},
                "art_style_tags": {"type": "array", "items": {"type": "string"}},
                "search_context": {"type": "string"},
            },
            "required": [
                "overall_theme",
                "event_type",
                "visual_style",
                "atmosphere_tags",
                "audience_tags",
                "notable_clues",
                "genre_hints",
                "movement_tags",
                "art_style_tags",
                "search_context",
            ],
        },
        "poster_text": {"type": "string"},
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "datetime": {"type": "string"},
                    "datetimes": {"type": "array", "items": {"type": "string"}},
                    "schedule": {"type": "array", "items": {"type": "string"}},
                    "time_info": {"type": "array", "items": {"type": "string"}},
                    "location": {"type": "string"},
                    "performers": {"type": "array", "items": {"type": "string"}},
                    "is_recurring": {"type": "boolean"},
                    "recurrence_pattern": {"type": ["string", "null"]},
                    "pricing": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "free": {"type": "boolean"},
                            "min": {"type": ["number", "null"]},
                            "max": {"type": ["number", "null"]},
                            "amount": {"type": ["number", "null"]},
                            "currency": {"type": ["string", "null"]},
                            "details": {"type": "string"},
                        },
                        "required": [
                            "free",
                            "min",
                            "max",
                            "amount",
                            "currency",
                            "details",
                        ],
                    },
                },
                "required": [
                    "title",
                    "description",
                    "datetime",
                    "datetimes",
                    "schedule",
                    "time_info",
                    "location",
                    "performers",
                    "is_recurring",
                    "recurrence_pattern",
                    "pricing",
                ],
            },
        },
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string"},
                    "entity_type": {"type": "string"},
                    "confidence": {"type": "number"},
                    "importance_score": {"type": "number"},
                    "insights": {"type": "string"},
                    "search_query": {"type": "string"},
                    "known_urls": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "spotify": {"type": ["string", "null"]},
                            "bandcamp": {"type": ["string", "null"]},
                            "instagram": {"type": ["string", "null"]},
                            "website": {"type": ["string", "null"]},
                        },
                        "required": ["spotify", "bandcamp", "instagram", "website"],
                    },
                },
                "required": [
                    "name",
                    "entity_type",
                    "confidence",
                    "importance_score",
                    "insights",
                    "search_query",
                    "known_urls",
                ],
            },
        },
        "website": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"url": {"type": "string"}, "source": {"type": "string"}},
            "required": ["url", "source"],
        },
        "moderation": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "is_safe": {"type": "boolean"},
                "rejection_reason": {"type": ["string", "null"]},
                "rejection_details": {"type": ["string", "null"]},
            },
            "required": ["is_safe", "rejection_reason", "rejection_details"],
        },
    },
    "required": [
        "vision_context",
        "poster_text",
        "events",
        "entities",
        "website",
        "moderation",
    ],
}

__all__ = ["VISION_JSON_SCHEMA", "VISION_JSON_SCHEMA_NAME"]
