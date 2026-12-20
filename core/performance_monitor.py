# core/performance_monitor.py

"""Utilities for tracking host performance and realtime latency."""

from __future__ import annotations

import psutil
import threading
import time
from collections import deque
from typing import Deque, Dict, Mapping


class RealtimeLatencyTracker:
    """Thread-safe helper that records latency samples for pipeline stages."""

    def __init__(self, max_samples: int = 100) -> None:
        """Initialise the tracker with a bounded history for each stage."""

        self._max_samples = max(1, int(max_samples))
        self._samples: Dict[str, Deque[float]] = {}
        self._inflight: Dict[str, float] = {}
        self._lock = threading.Lock()

    def start_stage(self, stage: str) -> None:
        """Record the start timestamp for a stage measurement."""

        normalized = stage.strip().lower()
        if not normalized:
            return
        now = time.perf_counter()
        with self._lock:
            self._inflight[normalized] = now

    def stop_stage(self, stage: str) -> float | None:
        """Complete a stage and store the elapsed duration in milliseconds."""

        normalized = stage.strip().lower()
        if not normalized:
            return None
        now = time.perf_counter()
        with self._lock:
            start = self._inflight.pop(normalized, None)
            if start is None:
                return None
            duration_ms = (now - start) * 1000.0
            self._append_sample_locked(normalized, duration_ms)
            return duration_ms

    def record_stage(self, stage: str, duration_ms: float) -> None:
        """Store an externally measured duration for the given stage."""

        normalized = stage.strip().lower()
        if not normalized or duration_ms < 0:
            return
        with self._lock:
            self._append_sample_locked(normalized, duration_ms)

    def snapshot(self) -> Dict[str, Dict[str, float]]:
        """Return aggregate latency statistics for all tracked stages."""

        with self._lock:
            summary: Dict[str, Dict[str, float]] = {}
            for stage, samples in self._samples.items():
                if not samples:
                    continue
                last = samples[-1]
                sample_list = list(samples)
                total = sum(sample_list)
                summary[stage] = {
                    "count": float(len(samples)),
                    "last_ms": last,
                    "avg_ms": total / len(samples),
                    "min_ms": min(sample_list),
                    "max_ms": max(sample_list),
                }
            return summary

    def clear(self) -> None:
        """Reset the tracker, discarding samples and inflight measurements."""

        with self._lock:
            self._samples.clear()
            self._inflight.clear()

    def _append_sample_locked(self, stage: str, duration_ms: float) -> None:
        """Append a measurement to the bounded deque for the given stage."""

        if stage not in self._samples:
            self._samples[stage] = deque(maxlen=self._max_samples)
        self._samples[stage].append(duration_ms)


def get_performance_metrics() -> Mapping[str, str]:
    """Return basic CPU, RAM, and GPU utilisation strings for the UI."""

    cpu_percent = psutil.cpu_percent(interval=None)
    memory_info = psutil.virtual_memory()
    ram_percent = memory_info.percent

    gpu_percent = "N/A"

    return {
        "cpu_usage": f"{cpu_percent:.1f}%",
        "ram_usage": f"{ram_percent:.1f}%",
        "gpu_usage": gpu_percent,
    }


__all__ = ["RealtimeLatencyTracker", "get_performance_metrics"]
