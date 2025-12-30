"""Tests for model service QR response helper."""

from unittest.mock import patch

import pytest

from apps.model_service.main import build_qr_response


def test_build_qr_response_computes_processing_time() -> None:
    start_time = 100.0

    with patch("apps.model_service.main.time.time", return_value=105.5):
        response = build_qr_response(start_time, url="https://example.com", success=True)

    assert response.url == "https://example.com"
    assert response.success is True
    assert response.processing_time == 5.5


def test_build_qr_response_handles_none_url() -> None:
    start_time = 200.0

    with patch("apps.model_service.main.time.time", return_value=200.2):
        response = build_qr_response(start_time, success=False)

    assert response.url is None
    assert response.success is False
    assert response.processing_time == pytest.approx(0.2)
