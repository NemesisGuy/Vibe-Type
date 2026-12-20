"""Tests for api.api input validation + token auth (audit A1/B11)."""
import unittest
from unittest.mock import patch

import api.api as api_mod


class TestApiValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = api_mod.app.test_client()

    def test_synthesize_missing_text_400(self):
        r = self.client.post("/api/v1/tts/kokoro/synthesize", json={"voice": "am_adam"})
        self.assertEqual(r.status_code, 400)

    def test_synthesize_nonstring_text_400(self):
        r = self.client.post("/api/v1/tts/kokoro/synthesize", json={"text": 123, "voice": "am_adam"})
        self.assertEqual(r.status_code, 400)

    def test_synthesize_bad_speed_400(self):
        r = self.client.post("/api/v1/tts/kokoro/synthesize",
                             json={"text": "hello", "voice": "am_adam", "speed": "fast"})
        self.assertEqual(r.status_code, 400)

    def test_synthesize_speed_out_of_range_400(self):
        r = self.client.post("/api/v1/tts/kokoro/speak",
                             json={"text": "hello", "voice": "am_adam", "speed": 9.0})
        self.assertEqual(r.status_code, 400)

    def test_speak_missing_voice_400(self):
        r = self.client.post("/api/v1/tts/kokoro/speak", json={"text": "hello"})
        self.assertEqual(r.status_code, 400)

    def test_phonemes_overlong_text_413(self):
        r = self.client.post("/api/v1/tts/kokoro/phonemes", json={"text": "x" * 5000})
        self.assertEqual(r.status_code, 413)

    def test_status_open_without_token(self):
        with patch.object(api_mod, "_API_TOKEN", "sekret"):
            r = self.client.get("/api/v1/status")
            self.assertEqual(r.status_code, 200)

    def test_token_required_when_configured(self):
        with patch.object(api_mod, "_API_TOKEN", "sekret"):
            r = self.client.post("/api/v1/tts/kokoro/speak", json={"text": "hi", "voice": "am_adam"})
            self.assertEqual(r.status_code, 401)
            r2 = self.client.post("/api/v1/tts/kokoro/speak", json={"text": "hi"},
                                  headers={"X-API-Key": "sekret"})
            # Auth passed; validation (missing voice) now runs -> 400 not 401
            self.assertEqual(r2.status_code, 400)


if __name__ == "__main__":
    unittest.main()
