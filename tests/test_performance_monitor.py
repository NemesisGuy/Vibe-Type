"""Tests for the realtime latency tracker utilities."""

from __future__ import annotations

import time
import unittest

from core.performance_monitor import RealtimeLatencyTracker


def test_start_stop_records_latency() -> None:
    """Ensure start/stop captures a non-negative duration and stores it."""

    tracker = RealtimeLatencyTracker(max_samples=5)
    tracker.start_stage("llm")
    time.sleep(0.001)
    duration = tracker.stop_stage("llm")
    assert duration is not None
    metrics = tracker.snapshot()
    assert "llm" in metrics
    assert metrics["llm"]["count"] == 1.0
    assert metrics["llm"]["last_ms"] >= 0.0


def test_record_stage_capped_history() -> None:
    """Verify that the tracker retains only the most recent samples."""

    tracker = RealtimeLatencyTracker(max_samples=2)
    tracker.record_stage("tts", 10.0)
    tracker.record_stage("tts", 20.0)
    tracker.record_stage("tts", 30.0)
    metrics = tracker.snapshot()["tts"]
    assert metrics["count"] == 2.0
    assert metrics["last_ms"] == 30.0
    assert metrics["min_ms"] == 20.0
    assert metrics["max_ms"] == 30.0


def test_negative_duration_ignored() -> None:
    """Confirm negative duration samples are discarded."""

    tracker = RealtimeLatencyTracker(max_samples=3)
    tracker.record_stage("invalid", -5.0)
    assert tracker.snapshot() == {}


class TestRealtimeLatencyTracker(unittest.TestCase):
    """unittest-discoverable wrappers (bare functions are skipped by unittest)."""

    def test_start_stop_records_latency(self) -> None:
        test_start_stop_records_latency()

    def test_record_stage_capped_history(self) -> None:
        test_record_stage_capped_history()

    def test_negative_duration_ignored(self) -> None:
        test_negative_duration_ignored()
