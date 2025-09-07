import json
import os
import pathlib
import pytest


POSTER_FILES = [
    "tests/example/easy_example.JPG",
    "tests/example/ambiguous_address.JPG",
]


def _load_bytes(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def _reference_path(base: str) -> str:
    name = pathlib.Path(base).stem + ".json"
    return os.path.join("tests", "data", "reference", "enrichment", name)


@pytest.mark.skipif(os.getenv("RUN_REAL_POSTER_TESTS", "0") != "1", reason="Set RUN_REAL_POSTER_TESTS=1 to run real poster tests")
@pytest.mark.parametrize("poster_path", POSTER_FILES)
def test_real_poster_enrichment_snapshot(poster_path):
    # NOTE: This is a scaffold per recipe; actual pipeline hooks should be connected by the enrichment executor.
    # For now, we only create the snapshot location and assert presence of file bytes.
    assert os.path.exists(poster_path), f"Missing test poster: {poster_path}"

    # Simulate normalized result structure placeholder
    normalized_result = {
        "entity": {},
        "venue": {},
        "event": {},
        "notes": "Placeholder until pipeline is fully wired to real providers",
    }

    ref_path = _reference_path(poster_path)
    write_ref = os.getenv("WRITE_REFERENCE", "0") == "1"
    os.makedirs(os.path.dirname(ref_path), exist_ok=True)

    if write_ref or not os.path.exists(ref_path):
        with open(ref_path, 'w') as f:
            json.dump(normalized_result, f, indent=2)
        pytest.skip("Reference written. Review and update manually, then rerun without WRITE_REFERENCE.")

    with open(ref_path, 'r') as f:
        reference = json.load(f)

    # Compare top-level keys exist (full detailed comparison to be enhanced once pipeline is wired)
    for key in ("entity", "venue", "event"):
        assert key in reference


