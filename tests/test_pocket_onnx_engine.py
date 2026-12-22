"""Tests for core.pocket_onnx_engine + _speak_pocket streaming preference/fallback."""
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

    def stream(self, text, voice=None, **kw):
        self.calls.append((text, voice))
        yield np.zeros(1200, dtype=np.float32)
        yield np.zeros(1200, dtype=np.float32)


class FakeOutputStream:
    """sounddevice OutputStream stand-in recording writes."""

    instances = []

    def __init__(self, samplerate=None, channels=1, dtype=None, device=None):
        self.samplerate = samplerate
        self.device = device
        self.writes = []
        FakeOutputStream.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def write(self, data):
        self.writes.append(np.asarray(data))


class TestPocketOnnxEngine(unittest.TestCase):
    def setUp(self):
        poe._runtime = None
        poe._warm_thread = None
        tts._dictation_stop_perf = None

    def tearDown(self):
        poe._runtime = None
        poe._warm_thread = None
        tts._dictation_stop_perf = None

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

    def test_synthesize_stream_yields_chunks_and_releases_lock(self):
        with patch("core.pocket_onnx_runtime.PocketTTSOnnx", FakeRuntime):
            chunks = list(poe.synthesize_stream("hello", "alba"))
        self.assertEqual(len(chunks), 2)
        self.assertTrue(all(sr == 24000 for _, sr in chunks))
        # Lock must be free again after the generator is exhausted.
        self.assertTrue(poe._synth_lock.acquire(blocking=False))
        poe._synth_lock.release()

    def test_prepare_async_loads_runtime_once(self):
        with patch("core.pocket_onnx_runtime.PocketTTSOnnx", FakeRuntime):
            thread = poe.prepare_pocket_onnx_async()
            self.assertIsNotNone(thread)
            thread.join(timeout=10)
            self.assertIsNotNone(poe._runtime)
            # Already loaded: no new warmup thread.
            self.assertIsNone(poe.prepare_pocket_onnx_async())

    def test_synthesize_stream_early_close_releases_lock(self):
        with patch("core.pocket_onnx_runtime.PocketTTSOnnx", FakeRuntime):
            gen = poe.synthesize_stream("hello", "alba")
            first, _sr = next(gen)
            self.assertEqual(len(first), 1200)
            gen.close()
        self.assertTrue(poe._synth_lock.acquire(blocking=False))
        poe._synth_lock.release()


class TestSpeakPocketPreference(unittest.TestCase):
    def setUp(self):
        FakeOutputStream.instances = []
        tts._dictation_stop_perf = None
        tts.tts_interrupt_event.clear()

    def _config(self):
        return {"tts_providers": {"Pocket TTS": {"enabled": True, "voice": "alba", "hf_token": ""}}}

    def test_onnx_streamed_preferred_over_worker(self):
        def fake_stream(text, voice, hf_token=""):
            yield np.zeros(1200, dtype=np.float32), 24000
            yield np.zeros(1200, dtype=np.float32), 24000

        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_stream", side_effect=fake_stream), \
             patch.object(tts, "sd") as mock_sd:
            mock_sd.OutputStream = FakeOutputStream
            tts._speak_pocket("hello", self._config(), device_index=9)
        self.assertEqual(len(FakeOutputStream.instances), 1)
        stream = FakeOutputStream.instances[0]
        self.assertEqual(stream.device, 9)
        self.assertEqual(stream.samplerate, 24000)
        self.assertEqual(sum(len(w) for w in stream.writes), 2400)

    def test_onnx_stream_failure_falls_back_to_worker(self):
        played = {}
        fake_worker = unittest.mock.MagicMock()
        fake_worker.synthesize.return_value = (np.zeros(1200, dtype=np.float32), 24000)
        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_stream", side_effect=RuntimeError("onnx boom")), \
             patch("core.pocket_engine.get_pocket_worker", return_value=fake_worker), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.update(device=device_index)):
            tts._speak_pocket("hello", self._config(), device_index=9)
        fake_worker.synthesize.assert_called_once()
        self.assertEqual(played["device"], 9)

    def test_onnx_unavailable_uses_worker(self):
        played = {}
        fake_worker = unittest.mock.MagicMock()
        fake_worker.synthesize.return_value = (np.zeros(1200, dtype=np.float32), 24000)
        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=False), \
             patch("core.pocket_engine.get_pocket_worker", return_value=fake_worker), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.update(device=device_index)):
            tts._speak_pocket("hello", self._config(), device_index=9)
        fake_worker.synthesize.assert_called_once()
        self.assertEqual(played["device"], 9)


class TestDictationStopTiming(unittest.TestCase):
    def tearDown(self):
        tts._dictation_stop_perf = None

    def test_age_consumed_once(self):
        tts.note_dictation_stopped()
        age = tts._consume_dictation_stop_age()
        self.assertIsNotNone(age)
        self.assertGreaterEqual(age, 0.0)
        self.assertIsNone(tts._consume_dictation_stop_age())

    def test_stale_age_ignored(self):
        tts.note_dictation_stopped(at=tts.time.perf_counter() - 600)
        self.assertIsNone(tts._consume_dictation_stop_age())


if __name__ == "__main__":
    unittest.main()
