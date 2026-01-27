from apps.agentic_gateway.api.routes import _compute_progress


def test_compute_progress_defaults_to_status() -> None:
    assert _compute_progress("queued", []) == 5
    assert _compute_progress("processing", []) == 20
    assert _compute_progress("compiling", []) == 70
    assert _compute_progress("compiled", []) == 100
    assert _compute_progress("failed", []) == 100


def test_compute_progress_event_overrides() -> None:
    events = [
        {"type": "agentic_inputs_ready"},
        {"type": "upload_started"},
        {"type": "upload_completed"},
        {"type": "draft_linked"},
    ]
    assert _compute_progress("processing", events) == 90


def test_compute_progress_completion_event() -> None:
    events = [{"type": "run_completed"}]
    assert _compute_progress("compiling", events) == 100
