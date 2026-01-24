from __future__ import annotations

import asyncio
import importlib
import json
from pathlib import Path

import pytest


def test_enrich_entities_cli_with_no_providers(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vision_payload = {
        "vision_context": {"search_context": "concert. jazz. at TivoliVredenburg, Utrecht"},
        "events": [
            {
                "title": "Footprints Festival",
                "location": "Utrecht",
                "performers": ["Derya Yildirim & Grup Simsek"],
            }
        ],
        "entities": [
            {
                "name": "Derya Yildirim & Grup Simsek",
                "entity_type": "musical_performer",
                "importance_score": 0.9,
                "confidence": 0.95,
            }
        ],
    }

    vision_path = tmp_path / "vision.json"
    vision_path.write_text(json.dumps(vision_payload), encoding="utf-8")

    cli = importlib.import_module("apps.agentic_gateway.cli")
    asyncio.run(
        cli.main_async(
            [
                "enrich-entities",
                "--vision",
                str(vision_path),
                "--providers",
                "none",
            ]
        )
    )

    output = capsys.readouterr().out.strip()
    payload = json.loads(output) if output else []
    assert payload == []
