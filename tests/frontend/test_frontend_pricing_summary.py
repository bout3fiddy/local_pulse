"""Tests for pricing summary helpers."""

from local_pulse.public_runtime.utils.pricing import build_pricing_summary


def test_build_pricing_summary_ignores_zero_amount_without_free() -> None:
    pricing = {
        "amount": 0,
        "currency": "EUR",
        "details": "Check ticketing link for pricing",
    }

    assert build_pricing_summary(pricing) is None
