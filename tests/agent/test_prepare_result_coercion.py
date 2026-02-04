from __future__ import annotations

from apps.agent.api.routes import _coerce_orchestrated_prepare_result


def test_coerce_prepare_result_uses_error_message_when_missing_bundle() -> None:
    payload = {
        "status": "failed",
        "error_message": "Output tool emit_prepared_bundle was not called.",
        "warnings": ["final tool missing"],
    }

    result = _coerce_orchestrated_prepare_result(payload)

    assert result.prepared_bundle is None
    assert result.status == "failed"
    assert result.error_message == "Output tool emit_prepared_bundle was not called."
    assert result.warnings == ["final tool missing"]
