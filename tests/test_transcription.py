"""Tests for core.transcription: typed errors, flags, timeout (audit A5/B1)."""
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import core.transcription as tr


def _fake_run_factory(output_text="hello world", create_output=True):
    def fake_run(command, **kwargs):
        if create_output:
            out_base = command[command.index("-of") + 1]
            with open(out_base + ".txt", "w", encoding="utf-8") as f:
                f.write(output_text)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")
    return fake_run


class TestTranscription(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.audio = os.path.join(self.tmpdir, "in.wav")
        with open(self.audio, "wb") as f:
            f.write(b"RIFF")
        self.cfg = {
            "whisper_model": "tiny",
            "whisper_execution_provider": "GPU",
            "language": "en",
            "whisper_beam_size": None,
            "whisper_threads": None,
        }

    def _run(self, cfg=None):
        with patch.object(tr, "_load_config", return_value=cfg or self.cfg), \
             patch.object(tr, "_find_executable", return_value="/fake/whisper-cli.exe"), \
             patch.object(tr, "_get_startup_info", return_value=None):
            return tr.transcribe_audio(self.audio)

    def test_success_returns_text_and_cleans_output(self):
        with patch.object(tr.subprocess, "run", side_effect=_fake_run_factory("hello world")):
            self.assertEqual(self._run(), "hello world")
        self.assertFalse(os.path.exists(os.path.join(self.tmpdir, "transcription_output.txt")))

    def test_gpu_provider_passes_no_gpu_flag(self):
        captured = {}
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            return _fake_run_factory("ok")(command, **kwargs)
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            self._run()
        self.assertNotIn("--gpu", captured["cmd"])
        self.assertNotIn("--no-gpu", captured["cmd"])

    def test_cpu_provider_passes_no_gpu_flag(self):
        captured = {}
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            return _fake_run_factory("ok")(command, **kwargs)
        cfg = dict(self.cfg, whisper_execution_provider="CPU")
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            self._run(cfg)
        self.assertIn("--no-gpu", captured["cmd"])

    def test_language_and_beam_and_threads_forwarded(self):
        captured = {}
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            captured["kwargs"] = kwargs
            return _fake_run_factory("ok")(command, **kwargs)
        cfg = dict(self.cfg, language="ja", whisper_beam_size=3, whisper_threads=4)
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            self._run(cfg)
        cmd = captured["cmd"]
        self.assertEqual(cmd[cmd.index("-l") + 1], "ja")
        self.assertEqual(cmd[cmd.index("-bs") + 1], "3")
        self.assertEqual(cmd[cmd.index("-t") + 1], "4")
        self.assertEqual(captured["kwargs"].get("timeout"), 180)

    def test_missing_output_file_raises_typed_error(self):
        with patch.object(tr.subprocess, "run", side_effect=_fake_run_factory(create_output=False)):
            with self.assertRaises(tr.TranscriptionError):
                self._run()

    def test_nonzero_exit_raises_typed_error(self):
        def fake_run(command, **kwargs):
            raise subprocess.CalledProcessError(3, command, stderr="boom")
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            with self.assertRaises(tr.TranscriptionError):
                self._run()

    def test_timeout_raises_typed_error(self):
        def fake_run(command, **kwargs):
            raise subprocess.TimeoutExpired(command, 180)
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            with self.assertRaises(tr.TranscriptionError):
                self._run()

    def test_vad_flag_forwarded_when_enabled_and_model_present(self):
        captured = {}
        real_exists = os.path.exists
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            return _fake_run_factory("ok")(command, **kwargs)
        def fake_exists(path):
            if "silero" in str(path):
                return True
            return real_exists(path)
        cfg = dict(self.cfg, whisper_vad=True)
        with patch.object(tr.subprocess, "run", side_effect=fake_run), \
             patch.object(tr.os.path, "exists", side_effect=fake_exists):
            self._run(cfg)
        cmd = captured["cmd"]
        self.assertIn("--vad", cmd)
        self.assertIn("-vm", cmd)

    def test_vad_threshold_forwarded(self):
        captured = {}
        real_exists = os.path.exists
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            return _fake_run_factory("ok")(command, **kwargs)
        def fake_exists(path):
            if "silero" in str(path):
                return True
            return real_exists(path)
        cfg = dict(self.cfg, whisper_vad=True, whisper_vad_threshold=0.35)
        with patch.object(tr.subprocess, "run", side_effect=fake_run), \
             patch.object(tr.os.path, "exists", side_effect=fake_exists):
            self._run(cfg)
        cmd = captured["cmd"]
        self.assertEqual(cmd[cmd.index("-vt") + 1], "0.35")

    def test_parakeet_engine_success(self):
        captured = {}
        def fake_run(command, **kwargs):
            captured["cmd"] = command
            return subprocess.CompletedProcess(command, 0, stdout="hello from parakeet\n", stderr="")
        cfg = dict(self.cfg, stt_engine="parakeet")
        with patch.object(tr.subprocess, "run", side_effect=fake_run):
            result = self._run(cfg)
        self.assertEqual(result, "hello from parakeet")
        self.assertEqual(captured["cmd"][1], "asr")

    def test_parakeet_unavailable_falls_back_to_whisper(self):
        cfg = dict(self.cfg, stt_engine="parakeet")
        with patch.object(tr, "_transcribe_parakeet", return_value=None), \
             patch.object(tr.subprocess, "run", side_effect=_fake_run_factory("whisper fallback")):
            self.assertEqual(self._run(cfg), "whisper fallback")

    def test_missing_executable_raises(self):
        with patch.object(tr, "_load_config", return_value=self.cfg), \
             patch.object(tr, "_find_executable", return_value=None):
            with self.assertRaises(tr.TranscriptionError):
                tr.transcribe_audio(self.audio)

    def test_missing_model_raises(self):
        with patch.object(tr, "_load_config", return_value=dict(self.cfg, whisper_model="nonexistent-model-xyz")), \
             patch.object(tr, "_find_executable", return_value="/fake/whisper-cli.exe"):
            with self.assertRaises(tr.TranscriptionError):
                tr.transcribe_audio(self.audio)


if __name__ == "__main__":
    unittest.main()
