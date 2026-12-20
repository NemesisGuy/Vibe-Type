import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from core.zipvoice_manager import ZipVoicePrompt
from core.zipvoice_runner import (
    ZIPVOICE_VENV_NAME,
    build_session_kwargs,
    get_zipvoice_python,
    synthesize_with_subprocess,
)


class ZipVoiceRunnerTests(unittest.TestCase):
    def test_get_zipvoice_python_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python_path = get_zipvoice_python(root)
            self.assertIsNone(python_path)

    def test_get_zipvoice_python_detects_windows_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts_dir = root / ZIPVOICE_VENV_NAME / "Scripts"
            scripts_dir.mkdir(parents=True)
            python_exe = scripts_dir / "python.exe"
            python_exe.write_text("", encoding="utf-8")
            detected = get_zipvoice_python(root)
            self.assertEqual(detected, python_exe)

    def test_build_session_kwargs_normalises_types(self):
        config = {
            "backend": "ONNX ",
            "model_dir": "models/zipvoice",
            "torch_checkpoint": "",
            "torch_device": " ",
            "vocoder_device": "cuda:0",
            "speed": "1.5",
            "guidance_scale": "2.25",
            "num_step": "16",
            "target_rms": "0.2",
            "t_shift": "1.1",
            "remove_long_sil": True,
            "max_total_seconds": "30",
            "num_thread": "8",
        }

        session_kwargs = build_session_kwargs(config)
        self.assertEqual(session_kwargs["backend"], "onnx")
        self.assertEqual(session_kwargs["providers"], ["CUDAExecutionProvider", "CPUExecutionProvider"])
        self.assertAlmostEqual(session_kwargs["speed"], 1.5)
        self.assertAlmostEqual(session_kwargs["guidance_scale"], 2.25)
        self.assertEqual(session_kwargs["num_step"], 16)
        self.assertAlmostEqual(session_kwargs["target_rms"], 0.2)
        self.assertAlmostEqual(session_kwargs["t_shift"], 1.1)
        self.assertTrue(session_kwargs["remove_long_sil"])
        self.assertAlmostEqual(session_kwargs["max_total_seconds"], 30.0)
        self.assertEqual(session_kwargs["num_thread"], 8)
        self.assertEqual(Path(session_kwargs["model_dir"]).name, "zipvoice")
        self.assertIsNone(session_kwargs["torch_checkpoint"])
        self.assertIsNone(session_kwargs["torch_device"])
        self.assertEqual(session_kwargs["vocoder_device"], "cuda:0")

    @mock.patch("core.zipvoice_runner.subprocess.run")
    def test_synthesize_with_subprocess_reads_output(self, mock_run):
        prompt = ZipVoicePrompt(wav_path="prompt.wav", prompt_text="Hello prompt")
        config = {"backend": "onnx"}

        def fake_run(cmd, **kwargs):
            output_index = cmd.index("--output") + 1
            output_path = Path(cmd[output_index])
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(output_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(22050)
                wav_file.writeframes(np.zeros(2205, dtype=np.int16).tobytes())
            return subprocess_completed(cmd)

        def subprocess_completed(cmd):
            return mock.Mock(returncode=0, stdout="{}", stderr="")

        mock_run.side_effect = fake_run

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scripts_dir = root / ZIPVOICE_VENV_NAME / "Scripts"
            scripts_dir.mkdir(parents=True)
            python_exe = scripts_dir / "python.exe"
            python_exe.write_text("", encoding="utf-8")

            audio, sample_rate = synthesize_with_subprocess(
                "Hello",
                config,
                prompt,
                project_root=root,
            )

        self.assertEqual(sample_rate, 22050)
        self.assertEqual(audio.dtype, np.float32)
        self.assertGreater(audio.size, 0)


if __name__ == "__main__":
    unittest.main()
