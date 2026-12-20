"""Tests for TTS test/speak device routing (audit follow-up 2026-12-20)."""
import io
import threading
import time
import unittest
import wave
from unittest.mock import MagicMock, patch

import numpy as np

import core.tts as tts


def _wav_bytes(seconds=0.1, rate=24000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes((np.sin(np.linspace(0, 3, int(rate * seconds))) * 10000).astype(np.int16).tobytes())
    return buf.getvalue()


class TestPiperDeviceRouting(unittest.TestCase):
    def test_piper_test_passes_device_index(self):
        instances = []

        class FakePiper:
            def __init__(self, model_path=None, execution_provider=None):
                self.stream_calls = []
                instances.append(self)

            def stream(self, text, speaker_name=None, length_scale=1.0, device_index=None):
                self.stream_calls.append({"text": text, "device_index": device_index})

        with patch.object(tts, "PiperTTS", FakePiper):
            tts.test_piper_voice("hello piper", "en_US-ryan-medium.onnx", None, 1.0, device_index=9)
            for _ in range(50):
                if instances and instances[0].stream_calls:
                    break
                time.sleep(0.1)
        self.assertTrue(instances, "PiperTTS was not constructed")
        self.assertEqual(instances[0].stream_calls[0]["device_index"], 9)


class TestOpenAITestVoice(unittest.TestCase):
    def test_openai_test_uses_timeout_wav_and_device(self):
        captured = {}
        played = {}

        class FakeResponse:
            content = _wav_bytes()

        class FakeSpeech:
            def create(self, **kwargs):
                captured.update(kwargs)
                return FakeResponse()

        class FakeClient:
            def __init__(self, api_key=None, timeout=None):
                captured["client_timeout"] = timeout
                self.audio = MagicMock()
                self.audio.speech = FakeSpeech()

        def fake_play(samples, rate, device=None):
            played["device"] = device
            played["rate"] = rate

        class FakeSD:
            @staticmethod
            def play(samples, rate, device=None):
                fake_play(samples, rate, device=device)

            @staticmethod
            def wait():
                pass

        with patch.object(tts, "OpenAI", FakeClient), patch.object(tts, "sd", FakeSD):
            tts.test_openai_voice("hello openai", "alloy", "sk-test", 1.0, device_index=9)
            for _ in range(50):
                if "device" in played:
                    break
                time.sleep(0.1)
        self.assertEqual(captured.get("client_timeout"), 30.0)
        self.assertEqual(captured.get("response_format"), "wav")
        self.assertEqual(played.get("device"), 9)


if __name__ == "__main__":
    unittest.main()
