"""Tests for core.neutts_engine + _speak_neutts routing (fake native lib)."""
import os
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import core.neutts_engine as ne
import core.tts as tts


class FakeLib:
    """Stand-in for the neutts.dll ctypes surface."""

    def __init__(self):
        self.calls = []
        self.voice_opened = None
        self.created = []

    def neutts_options_default(self):
        class Opt:
            n_threads = 0
            data_dir = b""
            neural_engine = 0
            telemetry = 0
            reserved = [0] * 4
        return Opt()

    def neutts_model_open(self, backbone, decoder, options, out):
        self.calls.append(("open", backbone, decoder))
        return 0

    def neutts_model_close(self, model):
        pass

    def neutts_voice_open(self, model, path, transcript, language, out):
        self.calls.append(("voice_open", path))
        self.voice_opened = (path, transcript, language)
        return 0

    def neutts_voice_open_ex(self, model, path, transcript, language, out, found):
        self.calls.append(("voice_open_ex", path))
        return 0

    def neutts_voice_create_ex(self, model, encoder, samples_ptr, n, sr, text, lang, out_path, found):
        with open(out_path.decode(), "wb") as f:
            f.write(b"MTVFAKE")
        self.created.append((out_path, text, lang))
        return 0

    def neutts_voice_close(self, voice):
        pass

    def neutts_synthesize(self, model, voice, text, lang, seed, out):
        self.calls.append(("synthesize", text))
        import ctypes as C
        arr = (C.c_float * 4800)()
        for i in range(4800):
            arr[i] = 0.1
        ptr = C.cast(arr, C.POINTER(C.c_float))
        self._last = (ptr, arr)
        return 0

    def neutts_audio_samples(self, audio, n_out):
        import ctypes as C
        ptr, _arr = self._last
        n_out._obj.value = 4800
        return ptr

    def neutts_audio_free(self, audio):
        pass

    def neutts_audio_cut_short(self, audio):
        return 0

    def neutts_last_error(self):
        return b"fake error"


class TestNeuttsEngineBasics(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.models_dir = os.path.join(self._tmp.name, "neutts")
        self.voices_dir = os.path.join(self._tmp.name, "neutts_voices")
        os.makedirs(self.models_dir)
        os.makedirs(self.voices_dir)
        ne._model = None

    def tearDown(self):
        ne._model = None

    def test_models_ready_requires_both_ggufs(self):
        with patch.object(ne, "neutts_models_dir", return_value=self.models_dir):
            self.assertFalse(ne.neutts_models_ready())
            open(os.path.join(self.models_dir, ne.BACKBONE_FILE), "wb").close()
            self.assertFalse(ne.neutts_models_ready())
            open(os.path.join(self.models_dir, ne.DECODER_FILE), "wb").close()
            self.assertTrue(ne.neutts_models_ready())

    def test_normalize_rejects_builtin(self):
        with self.assertRaises(ValueError):
            ne.normalize_neutts_voice_name("amelia")
        self.assertEqual(ne.normalize_neutts_voice_name("My Voice!"), "my-voice")

    def test_create_requires_transcript_and_encoder(self):
        sample = os.path.join(self._tmp.name, "s.wav")
        with open(sample, "wb") as f:
            f.write(b"x")
        with patch.object(ne, "neutts_voices_dir", return_value=self.voices_dir), \
             patch.object(ne, "neutts_models_dir", return_value=self.models_dir):
            with self.assertRaises(ValueError):
                ne.create_voice_embedding(sample, "v", transcript="")
            with self.assertRaises(FileNotFoundError):
                ne.create_voice_embedding(sample, "v", transcript="hello there")

    def test_create_writes_mtv_and_meta(self):
        import wave
        sample = os.path.join(self._tmp.name, "s.wav")
        with wave.open(sample, "wb") as wf:
            wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
            wf.writeframes(np.zeros(2400, dtype=np.int16).tobytes())
        open(os.path.join(self.models_dir, ne.ENCODER_FILE), "wb").close()
        fake = FakeLib()
        with patch.object(ne, "neutts_voices_dir", return_value=self.voices_dir), \
             patch.object(ne, "neutts_models_dir", return_value=self.models_dir), \
             patch.object(ne, "_load_lib", return_value=fake), \
             patch.object(ne, "_get_model", return_value=object()):
            dest = ne.create_voice_embedding(sample, "Clone Me", transcript="hello there friend")
        self.assertTrue(os.path.exists(dest))
        self.assertEqual(os.path.basename(dest), "clone-me.mtv")
        meta = ne._load_voice_meta("clone-me") if False else None
        import json
        meta = json.loads(open(os.path.join(self.voices_dir, "clone-me.json"), encoding="utf-8").read())
        self.assertEqual(meta["transcript"], "hello there friend")

    def test_delete_custom_voice(self):
        open(os.path.join(self.voices_dir, "mine.mtv"), "wb").close()
        open(os.path.join(self.voices_dir, "mine.json"), "w").close()
        with patch.object(ne, "neutts_voices_dir", return_value=self.voices_dir):
            removed = ne.delete_voice("mine")
        self.assertFalse(os.path.exists(os.path.join(self.voices_dir, "mine.mtv")))
        with patch.object(ne, "neutts_voices_dir", return_value=self.voices_dir):
            with self.assertRaises(ValueError):
                ne.delete_voice("amelia")
            with self.assertRaises(FileNotFoundError):
                ne.delete_voice("nope")

    def test_download_raises_permission_on_401(self):
        import urllib.error

        class FakeResp:
            status = 401
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

        with patch.object(ne, "neutts_models_dir", return_value=self.models_dir), \
             patch("urllib.request.urlopen", side_effect=fake_urlopen):
            with self.assertRaises(PermissionError):
                ne.download_neutts_models(hf_token="bad-token")


class TestSpeakNeuttsRouting(unittest.TestCase):
    def setUp(self):
        tts._dictation_stop_perf = None
        tts.tts_interrupt_event.clear()

    def _config(self):
        return {"tts_providers": {"NeuTTS Mini 1": {"enabled": True, "voice": "amelia", "hf_token": "", "language": "en", "seed": 0}}}

    def test_not_ready_logs_and_returns(self):
        with patch("core.neutts_engine.neutts_engine_ready", return_value=False):
            tts._speak_neutts("hello", self._config(), device_index=9)  # must not raise

    def test_batch_plays_whole_sentence(self):
        # Regression: playing each tiny stream chunk through its own
        # OutputStream restarted the device per chunk (slow/choppy GUI speech).
        # _speak_neutts must batch-synthesize per sentence and play once.
        played = []

        def fake_synth(text, voice, hf_token="", language="en", seed=0):
            return np.zeros(4800, dtype=np.float32), 24000

        with patch("core.neutts_engine.neutts_engine_ready", return_value=True), \
             patch("core.neutts_engine.neutts_models_ready", return_value=True), \
             patch("core.neutts_engine.synthesize", side_effect=fake_synth), \
             patch("core.neutts_engine.synthesize_stream", side_effect=AssertionError("stream path must not be used for playback")), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.append((len(s), sr, device_index))):
            tts._speak_neutts("hello there. second sentence.", self._config(), device_index=9)
        self.assertEqual(played, [(4800, 24000, 9)] * 2)

    def test_test_button_clears_stale_interrupt(self):
        # Regression: test tasks run outside _tts_worker (which clears the
        # interrupt flag). A stale flag silently killed every Settings test.
        played = []
        done = []

        def fake_synth(text, voice, hf_token="", language="en", seed=0):
            return np.zeros(2400, dtype=np.float32), 24000

        tts.tts_interrupt_event.set()  # stale interrupt from earlier double-click
        with patch("core.neutts_engine.neutts_engine_ready", return_value=True), \
             patch("core.neutts_engine.neutts_models_ready", return_value=True), \
             patch("core.neutts_engine.synthesize", side_effect=fake_synth), \
             patch.object(tts, "_play_samples_float", side_effect=lambda s, sr, device_index=None, label="": played.append(len(s))):
            tts.test_neutts_voice("hello test.", {"voice": "amelia", "language": "en"},
                                  device_index=9, on_done=lambda: done.append(1))
            import time as _t
            for _ in range(40):
                if done:
                    break
                _t.sleep(0.1)
        self.assertEqual(played, [2400])
        self.assertEqual(done, [1])
        self.assertFalse(tts.tts_interrupt_event.is_set())

    def test_engine_map_has_neutts(self):
        import inspect
        src = inspect.getsource(tts._tts_worker)
        self.assertIn("'NeuTTS Mini 1': _speak_neutts", src)

    def test_config_default_present(self):
        import core.config_manager as cm
        missing = os.path.join(tempfile.gettempdir(), "vibetype-no-such-config.json")
        with patch.object(cm, "get_config_path", return_value=missing), \
             patch.object(cm, "get_default_input_device_index", return_value=0):
            cfg = cm.load_config()
        self.assertIn("NeuTTS Mini 1", cfg["tts_providers"])
        self.assertEqual(cfg["tts_providers"]["NeuTTS Mini 1"]["voice"], "amelia")


if __name__ == "__main__":
    unittest.main()
