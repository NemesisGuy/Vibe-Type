"""Tests for core.audio_enhance resample/trim/gain + fallback (audit B4/B5)."""
import os
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

import core.audio_enhance as ae


class TestResampleAndPrep(unittest.TestCase):
    def test_16k_passthrough(self):
        data = np.zeros(16000, dtype=np.float32)
        self.assertIs(ae._resample_to_16k(16000, data), data)

    def test_48k_downsample_length(self):
        data = np.sin(np.linspace(0, 20, 48000)).astype(np.float32)
        out = ae._resample_to_16k(48000, data)
        self.assertEqual(len(out), 16000)

    def test_44100_downsample_length(self):
        data = np.sin(np.linspace(0, 20, 44100)).astype(np.float32)
        out = ae._resample_to_16k(44100, data)
        self.assertAlmostEqual(len(out), 16000, delta=2)

    def test_trim_removes_silence_pads(self):
        loud = np.full(8000, 0.2, dtype=np.float32)  # 0.5s of signal
        data = np.concatenate([np.zeros(16000, np.float32), loud, np.zeros(16000, np.float32)])
        out = ae._trim_and_normalize(data)
        self.assertLess(len(out), len(data))
        self.assertGreater(len(out), 8000)  # signal + 100ms pads kept

    def test_gain_boosts_quiet_but_caps_peak(self):
        data = np.full(16000, 0.01, dtype=np.float32)  # very quiet, -40 dBFS RMS
        out = ae._trim_and_normalize(data)
        rms_before = float(np.sqrt(np.mean(data ** 2)))
        rms_after = float(np.sqrt(np.mean(out ** 2)))
        self.assertGreater(rms_after, rms_before)
        self.assertLessEqual(float(np.max(np.abs(out))), 0.99)

    def test_silence_unchanged(self):
        data = np.zeros(16000, dtype=np.float32)
        out = ae._trim_and_normalize(data)
        self.assertEqual(float(np.max(np.abs(out))), 0.0)


class TestEnhanceFile(unittest.TestCase):
    def _write_wav(self, path, rate=48000, seconds=0.5, amp=0.05):
        data = (np.sin(np.linspace(0, 6, int(rate * seconds))) * amp * 32767).astype(np.int16)
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(data.tobytes())

    def test_missing_binaries_returns_none(self):
        with patch.object(ae, "_exe_path", return_value="/nonexistent/speech.exe"), \
             patch.object(ae, "_model_path", return_value="/nonexistent/model.gguf"):
            self.assertIsNone(ae.enhance_audio_file("whatever.wav"))

    def test_read_write_roundtrip_and_resample(self):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "in.wav")
            self._write_wav(src, rate=48000)
            rate, data = ae._read_wav_mono_f32(src)
            self.assertEqual(rate, 48000)
            self.assertGreater(float(np.max(np.abs(data))), 0.0)
            out16 = os.path.join(td, "out16.wav")
            ae._write_wav_mono_16k(out16, ae._resample_to_16k(rate, data))
            rate2, data2 = ae._read_wav_mono_f32(out16)
            self.assertEqual(rate2, 16000)
            self.assertAlmostEqual(len(data2), len(data) // 3, delta=2)


if __name__ == "__main__":
    unittest.main()
