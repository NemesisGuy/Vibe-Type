"""Tests for gui.mic_level.MicLevelMeter (extracted from settings_window)."""
import time
import unittest
from unittest.mock import patch

from gui.mic_level import MicLevelMeter


class FakeVar:
    def __init__(self, value=False):
        self.value = value

    def get(self):
        return self.value

    def set(self, v):
        self.value = v


class FakeWindow:
    def __init__(self):
        self.scheduled = []

    def winfo_exists(self):
        return True

    def after(self, delay, fn):
        self.scheduled.append(fn)
        return "id"


class FakeProgress:
    def __init__(self):
        self.value = None

    def configure(self, **kwargs):
        if "value" in kwargs:
            self.value = kwargs["value"]


class TestMicLevelMeter(unittest.TestCase):
    def _meter(self, levels):
        window = FakeWindow()
        enabled = FakeVar(False)
        text = FakeVar("Level meter off")
        progress = FakeProgress()
        meter = MicLevelMeter(window, enabled, text, lambda: 0)
        meter.progress = progress
        return meter, window, enabled, text, progress, levels

    def test_poll_updates_text_and_bar(self):
        def fake_levels(idx):
            yield (0.1, 0.2)
            yield (0.05, 0.1)

        meter, window, enabled, text, progress, _ = self._meter([])
        with patch("gui.mic_level.iter_input_levels", side_effect=fake_levels):
            enabled.set(True)
            meter.start()
            seen = ""
            for _ in range(50):
                meter._poll()
                seen = text.get()
                if "dBFS" in seen:
                    break
                time.sleep(0.05)
            self.assertIn("dBFS", seen)
            self.assertIsNotNone(progress.value)
            meter.stop()
        # stop() resets the label
        self.assertEqual(text.get(), "Level meter off")

    def test_no_device_disables(self):
        window = FakeWindow()
        enabled = FakeVar(True)
        text = FakeVar("Level meter off")
        meter = MicLevelMeter(window, enabled, text, lambda: None)
        meter.progress = FakeProgress()
        meter.start()
        self.assertFalse(enabled.get())
        self.assertIn("Select a microphone", text.get())

    def test_error_from_stream_reported(self):
        def boom(idx):
            raise OSError("device busy")
            yield  # pragma: no cover

        meter, window, enabled, text, progress, _ = self._meter([])
        with patch("gui.mic_level.iter_input_levels", side_effect=boom):
            enabled.set(True)
            meter.start()
            for _ in range(50):
                meter._poll()
                if "error" in text.get():
                    break
        self.assertIn("Level meter error", text.get())
        self.assertFalse(enabled.get())


if __name__ == "__main__":
    unittest.main()
