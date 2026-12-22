"""Tests for local runtime audio patches: WAV downmix + silence trim (voice cloning)."""
import os
import tempfile
import unittest
import wave

import numpy as np

from core.pocket_onnx_runtime import PocketTTSOnnx


def _bare_runtime(sample_rate=24000):
    runtime = object.__new__(PocketTTSOnnx)
    runtime.sample_rate = sample_rate
    return runtime


def _write_wav(path, samples, channels=1, sampwidth=2, framerate=24000):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(np.asarray(samples).tobytes())


class TestLoadAudioDownmix(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.runtime = _bare_runtime()

    def test_stereo_wav_downmixed_to_mono_length(self):
        # L=10000, R=20000 interleaved constant -> mono mean 15000, frames preserved.
        interleaved = np.tile(np.array([10000, 20000], dtype=np.int16), 2400)
        path = os.path.join(self._tmp.name, "stereo.wav")
        _write_wav(path, interleaved, channels=2)
        audio = self.runtime._load_audio(path)
        self.assertEqual(audio.shape, (1, 1, 2400))
        self.assertAlmostEqual(float(audio[0, 0, 0]), 15000 / 32768.0, places=5)

    def test_mono_wav_unchanged(self):
        path = os.path.join(self._tmp.name, "mono.wav")
        _write_wav(path, np.full(1200, 8192, dtype=np.int16))
        audio = self.runtime._load_audio(path)
        self.assertEqual(audio.shape, (1, 1, 1200))
        self.assertAlmostEqual(float(audio[0, 0, 0]), 0.25, places=5)

    def test_32bit_wav(self):
        path = os.path.join(self._tmp.name, "wide.wav")
        _write_wav(path, np.full(600, 1 << 30, dtype=np.int32), sampwidth=4)
        audio = self.runtime._load_audio(path)
        self.assertAlmostEqual(float(audio[0, 0, 0]), 0.5, places=5)


class TestTrimSilence(unittest.TestCase):
    def test_trims_leading_and_trailing_silence_with_padding(self):
        sr = 24000
        audio = np.concatenate([
            np.zeros(sr // 2, dtype=np.float32),          # 0.5s silence
            np.full(sr // 4, 0.5, dtype=np.float32),       # 0.25s tone
            np.zeros(sr // 2, dtype=np.float32),
        ])
        trimmed = PocketTTSOnnx._trim_silence(audio, sr)
        # ~0.25s tone + ~0.05s padding each side, well under the 1.25s original.
        self.assertLess(len(trimmed), int(sr * 0.5))
        self.assertGreater(len(trimmed), int(sr * 0.25))
        self.assertAlmostEqual(float(np.max(np.abs(trimmed))), 0.5)

    def test_all_silence_returned_unchanged(self):
        audio = np.zeros(1000, dtype=np.float32)
        trimmed = PocketTTSOnnx._trim_silence(audio, 24000)
        self.assertEqual(len(trimmed), 1000)

    def test_no_silence_unchanged(self):
        audio = np.full(1000, 0.4, dtype=np.float32)
        trimmed = PocketTTSOnnx._trim_silence(audio, 24000)
        self.assertEqual(len(trimmed), 1000)


if __name__ == "__main__":
    unittest.main()
