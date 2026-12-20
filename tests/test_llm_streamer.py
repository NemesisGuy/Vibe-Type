"""Regression test for the retired realtime subsystem."""

from __future__ import annotations

import importlib
import unittest


class TestRealtimeRemoval(unittest.TestCase):
    """Ensure the deprecated realtime package is no longer available."""

    def test_realtime_module_raises(self) -> None:
        """Importing `core.realtime` should fail with ModuleNotFoundError."""

        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("core.realtime")

    def test_generate_handles_http_error(self) -> None:
        """Backwards compatibility placeholder to keep unittest discovery stable."""

        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("core.realtime.llm_streamer")
