"""Tests for core.config_manager atomic save + lazy default device (audit A7/B7)."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

import core.config_manager as cm


class TestAtomicSave(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "config.json")

    def test_save_and_load_roundtrip_complete_file(self):
        cfg = cm.load_config()
        cfg["whisper_model"] = "small"
        with patch.object(cm, "get_config_path", return_value=self.path):
            cm.save_config(cfg)
            # File must be complete valid JSON (not truncated mid-write).
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            self.assertEqual(raw["whisper_model"], "small")
            self.assertFalse(os.path.exists(self.path + ".tmp"))
            loaded = cm.load_config()
            self.assertEqual(loaded["whisper_model"], "small")

    def test_corrupt_config_falls_back_to_defaults(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{not json!!")
        with patch.object(cm, "get_config_path", return_value=self.path):
            cfg = cm.load_config()
        self.assertIn("hotkeys", cfg)  # defaults, no exception

    def test_saved_index_avoids_default_probe(self):
        # With an explicit input_device_index in the file, load_config must
        # not call the (cached) PyAudio probe at all.
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"input_device_index": 7}, f)
        with patch.object(cm, "get_config_path", return_value=self.path), \
             patch.object(cm, "get_default_input_device_index", wraps=cm.get_default_input_device_index) as probe:
            cfg = cm.load_config()
        probe.assert_not_called()
        self.assertEqual(cfg["input_device_index"], 7)


class TestDefaultDeviceCache(unittest.TestCase):
    def test_probe_cached(self):
        cm._default_input_device_cache = None
        calls = []

        class FakePA:
            def get_default_input_device_info(self):
                calls.append(1)
                return {"index": 3}
            def terminate(self):
                pass

        with patch.object(cm.pyaudio, "PyAudio", return_value=FakePA()):
            self.assertEqual(cm.get_default_input_device_index(), 3)
            self.assertEqual(cm.get_default_input_device_index(), 3)
        self.assertEqual(len(calls), 1)

    def test_probe_failure_falls_back_to_zero(self):
        cm._default_input_device_cache = None
        def boom():
            raise RuntimeError("no audio subsystem")
        with patch.object(cm.pyaudio, "PyAudio", side_effect=boom):
            self.assertEqual(cm.get_default_input_device_index(), 0)
        cm._default_input_device_cache = None


if __name__ == "__main__":
    unittest.main()
