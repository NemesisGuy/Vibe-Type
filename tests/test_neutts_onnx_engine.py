"""Tests for core.neutts_onnx_engine + runtime grammar/RNG (no ONNX graphs needed)."""
import unittest
from unittest.mock import patch

import numpy as np

import core.neutts_onnx_engine as noe
import core.neutts_onnx_runtime as nor
import core.tts as tts


class TestAvailability(unittest.TestCase):
    def test_available_false_when_bundle_missing(self):
        with patch.object(noe, "neutts_onnx_bundle_dir", return_value="/nonexistent"):
            self.assertFalse(noe.neutts_onnx_available())

    def test_available_true_with_int8_variants(self):
        import os, tempfile
        with tempfile.TemporaryDirectory() as d:
            for f in ("event_head.onnx", "minitts_spm.model", "frames.npz",
                      "flow_head_int8.onnx", "minidec_batch_int8.onnx",
                      "backbone_step_cap1024_int8.onnx"):
                open(os.path.join(d, f), "wb").close()
            with patch.object(noe, "neutts_onnx_bundle_dir", return_value=d):
                self.assertTrue(noe.neutts_onnx_available())


class TestRNGReplica(unittest.TestCase):
    def test_mt19937_64_msvc_vectors(self):
        # MSVC std::mt19937_64 seed 0 first outputs (verified vs MSVC C++).
        g = nor._MT19937_64(0)
        self.assertEqual([g.next() for _ in range(5)],
                         [2947667278772165694, 18301848765998365067,
                          729919693006235833, 11021831128136023278,
                          10003392056472839596])

    def test_unit_float32_rounding(self):
        d = nor._Draws(0)
        vals = [d.gc.unit() for _ in range(3)]
        self.assertAlmostEqual(vals[0], 0.984812438, places=6)

    def test_gumbel_argmax(self):
        # Deterministic argmax of p/q with fixed q.
        logits = [0.0, 1.0, 2.0]
        q = [1.0, 1.0, 1.0]
        self.assertEqual(nor._gumbel_argmax(logits, q), 2)
        self.assertEqual(nor._gumbel_argmax(logits, q, [True, False, False]), 0)


class TestGrammar(unittest.TestCase):
    def test_pause_then_forced_start(self):
        g = nor._Grammar(3, True, until=0.04)
        forced, al = g.allowed(0)
        self.assertEqual(forced, nor.START0 + 2)  # 0.04/0.02 = slot 2

    def test_stress_allows_durations(self):
        g = nor._Grammar(3, False)
        g.advance(nor.START0 + 1, 0)
        forced, al = g.allowed(0)
        self.assertEqual(forced, -1)
        self.assertTrue(all(al[nor.DUR0 + i] for i in range(1, 101)))


class TestSpeakNeuttsPreference(unittest.TestCase):
    def setUp(self):
        tts._dictation_stop_perf = None
        tts.tts_interrupt_event.clear()

    def _config(self, prefer=False):
        return {"tts_providers": {"NeuTTS Mini 1": {
            "enabled": True, "voice": "amelia", "hf_token": "", "language": "en",
            "seed": 0, "prefer_onnx": prefer}}}

    def test_native_preferred_by_default(self):
        played = []

        def fake_native(text, voice, hf_token="", language="en", seed=0):
            return np.zeros(2400, dtype=np.float32), 24000

        with patch("core.neutts_onnx_engine.neutts_onnx_available", return_value=True), \
             patch("core.neutts_engine.neutts_engine_ready", return_value=True), \
             patch("core.neutts_engine.neutts_models_ready", return_value=True), \
             patch("core.neutts_engine.synthesize", side_effect=fake_native), \
             patch("core.neutts_onnx_engine.synthesize_voice",
                   side_effect=AssertionError("ONNX must not be used by default")), \
             patch.object(tts, "_play_samples_float",
                          side_effect=lambda s, sr, device_index=None, label="": played.append(len(s))):
            tts._speak_neutts("hello there.", self._config(False), device_index=9)
        self.assertEqual(played, [2400])

    def test_onnx_used_when_preferred(self):
        played = []

        def fake_onnx(units, voice, seed=0, language="en"):
            return np.zeros(2400, dtype=np.float32), 24000

        with patch("core.neutts_onnx_engine.neutts_onnx_available", return_value=True), \
             patch("core.neutts_onnx_engine.synthesize_voice", side_effect=fake_onnx), \
             patch("core.neutts_engine.synthesize",
                   side_effect=AssertionError("native must not be used when ONNX preferred")), \
             patch.object(tts, "_play_samples_float",
                          side_effect=lambda s, sr, device_index=None, label="": played.append(len(s))):
            tts._speak_neutts("hello there.", self._config(True), device_index=9)
        self.assertEqual(played, [2400])


if __name__ == "__main__":
    unittest.main()
