"""Tests for date detection utilities."""

from apps.frontend.services.date_service import contains_date_info


def test_contains_date_info_multilingual_keywords() -> None:
    assert contains_date_info("vendredi 12") is True
    assert contains_date_info("miércoles 13") is True


def test_contains_date_info_rejects_time_only() -> None:
    assert contains_date_info("19:00") is False
