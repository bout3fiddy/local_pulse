"""Tests for pricing summary helpers."""

from typing import Any

import pytest

from local_pulse.public_runtime.utils.pricing import build_pricing_summary


def test_build_pricing_summary_ignores_zero_amount_without_free() -> None:
    pricing = {
        "amount": 0,
        "currency": "EUR",
        "details": "Check ticketing link for pricing",
    }

    assert build_pricing_summary(pricing) is None


def test_build_pricing_summary_returns_none_for_none_input() -> None:
    assert build_pricing_summary(None) is None


def test_build_pricing_summary_keeps_free_string_without_numeric(monkeypatch: pytest.MonkeyPatch) -> None:
    from local_pulse.public_runtime.utils import pricing as pricing_module

    monkeypatch.setattr(pricing_module, "parse_raw_pricing", lambda _value: {})

    summary = build_pricing_summary("Free entry all night")

    assert summary == {"free": True}


def test_build_pricing_summary_merges_numeric_and_free_from_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.utils import pricing as pricing_module

    monkeypatch.setattr(
        pricing_module,
        "parse_raw_pricing",
        lambda _value: {"amount": 12, "currency": "EUR"},
    )

    summary = build_pricing_summary("12 EUR, free before 22:00")

    assert summary == {"amount": 12, "currency": "EUR", "free": True}


def test_build_pricing_summary_includes_zero_amount_when_free(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.utils import pricing as pricing_module

    monkeypatch.setattr(
        pricing_module,
        "parse_raw_pricing",
        lambda _value: {"amount": 0, "currency": "EUR", "free": True},
    )

    summary = build_pricing_summary({"amount": 0, "currency": "EUR", "free": True})

    assert summary == {"free": True, "amount": 0, "currency": "EUR"}


def test_build_pricing_summary_omits_zero_min_max_without_free() -> None:
    summary = build_pricing_summary({"min": 0, "max": 0, "currency": "EUR"})

    assert summary is None


@pytest.mark.parametrize(
    ("input_payload", "expected"),
    [
        ({"min": 10, "max": 15, "currency": "EUR"}, {"min": 10, "max": 15, "currency": "EUR"}),
        ({"amount": 18}, {"amount": 18}),
        ("unexpected", None),
    ],
)
def test_build_pricing_summary_handles_additional_shapes(
    input_payload: Any,
    expected: dict[str, Any] | None,
) -> None:
    assert build_pricing_summary(input_payload) == expected
