"""Tests for core.app_state._processing_task typed-result handling (audit A5)."""
import unittest
from unittest.mock import patch

import core.app_state as app_state
import core.transcription as transcription


class TestProcessingTask(unittest.TestCase):
    def setUp(self):
        self.cfg = {
            "enable_text_injection": True,
            "audio": {"enhance_enabled": False, "speak_transcription_result": False},
            "privacy": {},
        }
        self.statuses = []

    def _run(self, transcribe_side_effect, transcribe_return=None):
        def fake_transcribe(path):
            if transcribe_side_effect is not None:
                raise transcribe_side_effect
            return transcribe_return

        with patch.object(app_state, "load_config", return_value=self.cfg), \
             patch.object(transcription, "transcribe_audio", side_effect=fake_transcribe), \
             patch.object(app_state.core.audio_enhance, "enhance_audio_file", return_value=None), \
             patch.object(app_state.core.text_injection, "inject_text") as inject, \
             patch.object(app_state.core.clipboard_manager, "copy_to_clipboard") as copy, \
             patch.object(app_state.core.transcript_saver, "save_transcript"), \
             patch.object(app_state.core.tts, "speak_text"), \
             patch.object(app_state, "_update_status", side_effect=lambda s: self.statuses.append(s)), \
             patch.object(app_state, "increment_usage"):
            app_state._processing_task(False, None, "nonexistent_session.wav")
        return inject, copy

    def test_transcript_containing_error_word_is_delivered(self):
        inject, copy = self._run(None, "please fix the error handling code")
        inject.assert_called_once_with("please fix the error handling code")
        copy.assert_called_once()
        self.assertEqual(self.statuses[-1], "Idle")

    def test_transcription_error_skips_delivery_and_idles(self):
        inject, copy = self._run(transcription.TranscriptionError("model missing"))
        inject.assert_not_called()
        copy.assert_not_called()
        self.assertEqual(self.statuses[-1], "Idle")

    def test_empty_transcript_skips_delivery(self):
        inject, copy = self._run(None, "")
        inject.assert_not_called()
        self.assertEqual(self.statuses[-1], "Idle")


if __name__ == "__main__":
    unittest.main()
