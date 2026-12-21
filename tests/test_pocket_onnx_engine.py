"""Tests for core.pocket_onnx_engine + _speak_pocket preference/fallback."""
import unittest
from unittest.mock import patch

import numpy as np

import core.pocket_onnx_engine as poe
import core.tts as tts


class FakeRuntime:
    sample_rate = 24000

    def __init__(self, *a, **kw):
        self.calls = []

    def generate(self, text, voice=None):
        self.calls.append((text, voice))
        return np.zeros(2400, dtype=np.float32)


class TestPocketOnnxEngine(unittest.TestCase):
    def setUp(self):
        poe._runtime = None

    def tearDown(self):
        poe._runtime = None

    def test_synthesize_uses_runtime_once(self):
        with patch("core.pocket_onnx_runtime.PocketTTSOnnx", FakeRuntime):
            samples, rate = poe.synthesize_with_bundle("hello", "alba")
            samples2, _ = poe.synthesize_with_bundle("again", "alba")
        self.assertEqual(rate, 24000)
        self.assertEqual(len(samples), 2400)
        self.assertEqual(len(samples2), 2400)

    def test_available_checks_bundle_files(self):
        with patch.object(poe, "bundle_dir", return_value="/nonexistent"):
            self.assertFalse(poe.pocket_onnx_available())


class TestSpeakPocketPreference(unittest.TestCase):
    def _config(self):
        return {"tts_providers": {"Pocket TTS": {"enabled": True, "voice": "alba", "hf_token": ""}}}

    def test_onnx_preferred_over_worker(self):
        played = {}
        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_with_bundle", return_value=(np.zeros(2400, dtype=np.float32), 24000)) as onnx_synth, \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.update(sr=sr, device=device_index)):
            tts._speak_pocket("hello", self._config(), device_index=9)
        onnx_synth.assert_called_once()
        self.assertEqual(played["device"], 9)

    def test_onnx_failure_falls_back_to_worker(self):
        played = {}
        fake_worker = unittest.mock.MagicMock()
        fake_worker.synthesize.return_value = (np.zeros(1200, dtype=np.float32), 24000)
        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_with_bundle", side_effect=RuntimeError("onnx boom")), \
             patch("core.pocket_engine.get_pocket_worker", return_value=fake_worker), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.update(device=device_index)):
            tts._speak_pocket("hello", self._config(), device_index=9)
        fake_worker.synthesize.assert_called_once()
        self.assertEqual(played["device"], 9)


if __name__ == "__main__":
    unittest.main()
