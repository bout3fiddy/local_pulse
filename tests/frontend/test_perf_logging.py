from __future__ import annotations

import logging

from local_pulse.public_runtime.utils import perf_logging


def test_log_timing_logs_when_over_threshold(caplog, monkeypatch) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(perf_logging.time, "perf_counter", lambda: 0.25)

    perf_logging.log_timing(
        logger=logging.getLogger("perf-test"),
        label="perf.over.threshold",
        start=0.0,
        threshold_ms=200.0,
    )

    assert "perf.over.threshold" in caplog.text


def test_log_timing_skips_under_threshold(caplog, monkeypatch) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(perf_logging.time, "perf_counter", lambda: 0.05)

    perf_logging.log_timing(
        logger=logging.getLogger("perf-test"),
        label="perf.under.threshold",
        start=0.0,
        threshold_ms=200.0,
    )

    assert "perf.under.threshold" not in caplog.text


def test_log_timing_always_logs(caplog, monkeypatch) -> None:
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(perf_logging.time, "perf_counter", lambda: 0.0)

    perf_logging.log_timing_always(
        logger=logging.getLogger("perf-test"),
        label="perf.always",
        start=0.0,
    )

    assert "perf.always" in caplog.text
