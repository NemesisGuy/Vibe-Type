"""Tests for core.audio_capture per-session recording (audit A3/A4/B4)."""
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import core.audio_capture as ac


class FakeStream:
    def read(self, chunk_size, exception_on_overflow=False):
        time.sleep(0.01)
        return b"\x01\x00" * chunk_size

    def stop_stream(self):
        pass

    def close(self):
        pass


class FakePA:
    def get_sample_size(self, fmt):
        return 2

    def terminate(self):
        pass


class TestCaptureSessions(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def test_successful_capture_returns_path_and_ok(self):
        out = os.path.join(self.tmpdir, "session.wav")
        with patch.object(ac.pyaudio, "PyAudio", return_value=FakePA()), \
             patch.object(ac, "_open_input_stream", return_value=(FakeStream(), 16000)), \
             patch.object(ac, "resolve_input_device_index", return_value=0):
            started = ac.start_capture(out)
            self.assertEqual(started, out)
            time.sleep(0.4)
            stopped = ac.stop_capture()
        self.assertEqual(stopped, out)
        self.assertTrue(ac.last_capture_ok)
        self.assertGreater(os.path.getsize(out), 0)

    def test_failed_open_returns_none_not_stale_file(self):
        out = os.path.join(self.tmpdir, "failed.wav")
        with patch.object(ac.pyaudio, "PyAudio", return_value=FakePA()), \
             patch.object(ac, "_open_input_stream", side_effect=OSError("device busy")), \
             patch.object(ac, "resolve_input_device_index", return_value=0):
            ac.start_capture(out)
            time.sleep(0.4)
            stopped = ac.stop_capture()
        self.assertIsNone(stopped)
        self.assertFalse(ac.last_capture_ok)

    def test_generated_filename_is_unique_per_session(self):
        with patch.object(ac.pyaudio, "PyAudio", return_value=FakePA()), \
             patch.object(ac, "_open_input_stream", return_value=(FakeStream(), 16000)), \
             patch.object(ac, "resolve_input_device_index", return_value=0):
            p1 = ac.start_capture()
            time.sleep(0.15)
            ac.stop_capture()
            p2 = ac.start_capture()
            time.sleep(0.15)
            ac.stop_capture()
        self.assertNotEqual(p1, p2)
        for p in (p1, p2):
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    unittest.main()
