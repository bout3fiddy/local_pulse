from apps.agent.pipeline.pulse_script_verifier import (
    build_verifier_guidance,
    parse_verifier_response,
)


def test_parse_verifier_response_valid() -> None:
    payload = """
    {
      "approved": true,
      "issues": [
        {
          "type": "missing_required_field",
          "severity": "high",
          "location": "Date line",
          "summary": "Missing date",
          "detail": "No date field found.",
          "suggested_fix": "Re-run compiler with date guidance."
        }
      ],
      "notes": ["ok"]
    }
    """
    result = parse_verifier_response(payload)
    assert result.approved is True
    assert len(result.issues) == 1
    assert result.issues[0].type == "missing_required_field"
    assert result.issues[0].severity == "high"
    assert result.notes == ["ok"]


def test_parse_verifier_response_invalid_json() -> None:
    result = parse_verifier_response("not json")
    assert result.approved is False
    assert result.issues
    assert result.issues[0].type == "invalid_response"


def test_build_verifier_guidance_includes_issue() -> None:
    payload = """
    {
      "approved": false,
      "issues": [
        {
          "type": "mismatched_entity_url",
          "severity": "medium",
          "summary": "Spotify URL mismatch",
          "detail": "URL belongs to a different artist."
        }
      ],
      "notes": []
    }
    """
    result = parse_verifier_response(payload)
    guidance = build_verifier_guidance(result)
    assert "mismatched_entity_url" in guidance
