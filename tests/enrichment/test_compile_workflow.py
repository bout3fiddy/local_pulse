from local_pulse.pipeline.enrichment.workflow.compile_steps import CompileWorkflow


def test_build_search_blob_accepts_json_string_venue_data() -> None:
    workflow = object.__new__(CompileWorkflow)

    search_blob = workflow._build_search_blob(
        vision_result={
            "events": [
                {
                    "title": "Poster Title",
                    "schedule": ["Thursday, 2 April 2026"],
                    "datetimes": ["2026-04-02T20:00:00+02:00"],
                    "location": "Cloud Nine, TivoliVredenburg, Utrecht",
                    "performers": ["Pitou"],
                }
            ],
            "entities": [],
        },
        venue_data={"name": "TivoliVredenburg", "address": "Vredenburgkade 11, Utrecht"},
        event_data={
            "title": "Pitou",
            "genre_tags": ["folk"],
            "vibe_tags": ["intimate"],
            "type_tags": ["concert"],
            "description": "Album release show.",
            "description_paragraphs": ["Support by Emma Hessels."],
        },
    )

    assert search_blob["title"] == "Pitou"
    assert search_blob["venue_name"] == "TivoliVredenburg"
    assert search_blob["venue_address"] == "Vredenburgkade 11, Utrecht"
    assert search_blob["genre_tags"] == ["folk"]
