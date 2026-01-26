from __future__ import annotations

import httpx

from apps.agentic_gateway.api.routes import _extract_quota_error
from apps.shared.error_messages import AuthErrorMessages


def test_extract_quota_error() -> None:
    response = httpx.Response(
        403,
        json={"detail": AuthErrorMessages.UPLOAD_LIMIT_REACHED},
    )
    assert _extract_quota_error(response) == AuthErrorMessages.UPLOAD_LIMIT_REACHED

    other_response = httpx.Response(403, json={"detail": "other"})
    assert _extract_quota_error(other_response) is None

    non_quota = httpx.Response(400, json={"detail": AuthErrorMessages.UPLOAD_LIMIT_REACHED})
    assert _extract_quota_error(non_quota) is None
