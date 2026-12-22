"""Tests for core.pocket_onnx_engine + _speak_pocket streaming preference/fallback."""
import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import core.pocket_onnx_engine as poe
import core.tts as tts


FAKE_MANIFEST = [
    {"module": "transformer.layers.0.self_attn", "key": "cache", "input_name": "state_0",
     "shape": [2, 1, 4, 2, 2], "dtype": "float32"},
    {"module": "transformer.layers.0.self_attn", "key": "current_end", "input_name": "state_1",
     "shape": [0], "dtype": "float32"},
    {"module": "transformer.layers.0.self_attn", "key": "step", "input_name": "state_2",
     "shape": [1], "dtype": "int64"},
]


class FakeRuntime:
    sample_rate = 24000
    flow_state_manifest = FAKE_MANIFEST

    def __init__(self, *a, **kw):
        self.calls = []
        self.step_value = 7

    def generate(self, text, voice=None):
        self.calls.append((text, voice))
        return np.zeros(2400, dtype=np.float32)

    def stream(self, text, voice=None, **kw):
        self.calls.append((text, voice))
        yield np.zeros(1200, dtype=np.float32)
        yield np.zeros(1200, dtype=np.float32)

    def prepare_voice_state(self, voice):
        return {
            "state_0": np.ones((2, 1, 4, 2, 2), dtype=np.float32),
            "state_1": np.zeros((0,), dtype=np.float32),
            "state_2": np.array([self.step_value], dtype=np.int64),
        }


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

    def test_split_sentences(self):
        self.assertEqual(poe.split_sentences("One. Two?  Three!\nFour"),
                         ["One.", "Two?", "Three!", "Four"])
        self.assertEqual(poe.split_sentences(""), [])
        self.assertEqual(poe.split_sentences(None), [])

    def test_sentence_groups_grow_1_2_3(self):
        fake = FakeRuntime()
        with patch.object(poe, "_get_runtime", return_value=fake):
            groups = list(poe.synthesize_sentence_groups("S1. S2. S3. S4. S5. S6. S7.", "alba"))
        self.assertEqual([c[0] for c in fake.calls],
                         ["S1.", "S2. S3.", "S4. S5. S6.", "S7."])
        self.assertEqual(len(groups), 4)
        self.assertTrue(all(sr == 24000 for _, sr in groups))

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


class TestCreateVoiceEmbedding(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.voices_dir = os.path.join(self._tmp.name, "pocket_voices")
        self.sample = os.path.join(self._tmp.name, "sample.wav")
        with open(self.sample, "wb") as f:
            f.write(b"RIFFfake")
        self.fake = FakeRuntime()
        poe._runtime = None
        poe._warm_thread = None

    def tearDown(self):
        poe._runtime = None
        poe._warm_thread = None

    def _create(self, name="My Voice!", **kw):
        with patch.object(poe, "pocket_voices_dir", return_value=self.voices_dir), \
             patch.object(poe, "_get_runtime", return_value=self.fake):
            return poe.create_voice_embedding(self.sample, name, **kw)

    def test_saves_safetensors_in_kyutai_format(self):
        dest = self._create()
        self.assertEqual(os.path.basename(dest), "my-voice.safetensors")
        self.assertTrue(os.path.exists(dest))

        from safetensors.numpy import load_file
        flat = load_file(dest)
        # Zero-size current_end is skipped; cache + step exported as module/key.
        self.assertEqual(
            set(flat),
            {"transformer.layers.0.self_attn/cache", "transformer.layers.0.self_attn/step"},
        )
        self.assertEqual(flat["transformer.layers.0.self_attn/cache"].shape, (2, 1, 4, 2, 2))
        self.assertEqual(flat["transformer.layers.0.self_attn/step"].dtype, np.int64)

        # Round-trips through the real runtime loader shape.
        from core.pocket_onnx_runtime import PocketTTSOnnx
        nested = PocketTTSOnnx._import_model_state_file(dest)
        self.assertEqual(int(nested["transformer.layers.0.self_attn"]["step"][0]), 7)

    def test_missing_audio_raises(self):
        with patch.object(poe, "pocket_voices_dir", return_value=self.voices_dir):
            with self.assertRaises(FileNotFoundError):
                poe.create_voice_embedding(os.path.join(self._tmp.name, "nope.wav"), "x")

    def test_invalid_name_raises(self):
        with self.assertRaises(ValueError):
            poe.normalize_voice_name("!!!")

    def test_normalize_voice_name(self):
        self.assertEqual(poe.normalize_voice_name("  Bricktop 2! "), "bricktop-2")
        self.assertEqual(poe.normalize_voice_name("../../evil"), "evil")

    def test_delete_removes_file_and_clears_caches(self):
        dest = self._create("To Delete")
        self.fake._voice_cache = {dest: 1, "to-delete": 2}
        self.fake._voice_state_cache = {dest: 3}
        poe._runtime = self.fake
        with patch.object(poe, "pocket_voices_dir", return_value=self.voices_dir):
            deleted = poe.delete_voice_embedding("to delete!")
        self.assertEqual(deleted, dest)
        self.assertFalse(os.path.exists(dest))
        self.assertEqual(self.fake._voice_cache, {})
        self.assertEqual(self.fake._voice_state_cache, {})

    def test_delete_missing_or_builtin_raises(self):
        with patch.object(poe, "pocket_voices_dir", return_value=self.voices_dir):
            with self.assertRaises(FileNotFoundError):
                poe.delete_voice_embedding("never-created")
            with self.assertRaises(FileNotFoundError):
                poe.delete_voice_embedding("alba")

    def test_existing_requires_overwrite(self):
        self._create("dup")
        with self.assertRaises(FileExistsError):
            self._create("dup")
        # Overwrite replaces content (step value changes).
        self.fake.step_value = 42
        dest = self._create("dup", overwrite=True)
        from safetensors.numpy import load_file
        flat = load_file(dest)
        self.assertEqual(int(flat["transformer.layers.0.self_attn/step"][0]), 42)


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

    def _config_grouped(self):
        return {"tts_providers": {"Pocket TTS": {"enabled": True, "voice": "alba", "hf_token": "", "streaming": False}}}

    def test_grouped_mode_plays_without_streaming(self):
        FakeOutputStream.instances = []

        def fake_groups(text, voice, hf_token=""):
            yield np.zeros(1200, dtype=np.float32), 24000
            yield np.zeros(2400, dtype=np.float32), 24000

        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_stream", side_effect=AssertionError("stream must not be used")), \
             patch("core.pocket_onnx_engine.synthesize_sentence_groups", side_effect=fake_groups), \
             patch.object(tts, "sd") as mock_sd:
            mock_sd.OutputStream = FakeOutputStream
            tts._speak_pocket("hello world. second sentence here.", self._config_grouped(), device_index=9)
        self.assertEqual(len(FakeOutputStream.instances), 1)
        stream = FakeOutputStream.instances[0]
        self.assertEqual(stream.device, 9)
        self.assertEqual(sum(len(w) for w in stream.writes), 3600)

    def test_grouped_failure_before_audio_falls_back(self):
        played = {}
        fake_worker = unittest.mock.MagicMock()
        fake_worker.synthesize.return_value = (np.zeros(1200, dtype=np.float32), 24000)
        with patch("core.pocket_onnx_engine.pocket_onnx_available", return_value=True), \
             patch("core.pocket_onnx_engine.synthesize_sentence_groups", side_effect=RuntimeError("group boom")), \
             patch("core.pocket_onnx_engine.synthesize_stream", side_effect=RuntimeError("stream boom")), \
             patch("core.pocket_engine.get_pocket_worker", return_value=fake_worker), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.update(device=device_index)):
            tts._speak_pocket("hello", self._config_grouped(), device_index=9)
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
