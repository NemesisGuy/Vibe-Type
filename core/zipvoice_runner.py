"""Utilities for running ZipVoice from the dedicated virtual environment."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Tuple

import numpy as np

from core.zipvoice_manager import ZipVoicePrompt
from core.utils import get_resource_path

logger = logging.getLogger(__name__)

ZIPVOICE_VENV_NAME = ".venv_zipvoice"
DEFAULT_TIMEOUT_SECONDS = 300.0


def _resolve_path_candidate(value: Optional[str]) -> Optional[str]:
    """Return an absolute path for user supplied ZipVoice assets."""

    if not value:
        return None
    candidate = Path(os.path.expanduser(str(value)))
    if not candidate.is_absolute():
        candidate = Path(get_resource_path(str(value)))
    return str(candidate)


def _clean_float(config: Mapping[str, Any], key: str, default: Optional[float]) -> Optional[float]:
    """Convert the specified config entry to a float when possible."""

    value = config.get(key, default)
    if value is None:
        return default
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        logger.warning("Invalid ZipVoice float setting '%s': %s. Using default %s.", key, value, default)
        return default


def _clean_int(config: Mapping[str, Any], key: str, default: Optional[int]) -> Optional[int]:
    """Convert the specified config entry to an integer when possible."""

    value = config.get(key, default)
    if value is None:
        return default
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return default
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        logger.warning("Invalid ZipVoice integer setting '%s': %s. Using default %s.", key, value, default)
        return default


def build_session_kwargs(zipvoice_config: Mapping[str, Any]) -> Dict[str, Any]:
    """Translate user configuration into ZipVoice session keyword arguments."""

    backend = (zipvoice_config.get("backend") or "onnx").strip().lower()
    model_name = zipvoice_config.get("model_name", "zipvoice") or "zipvoice"

    providers: Optional[list[str]]
    if backend == "onnx":
        providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
    else:
        providers = None

    torch_device = zipvoice_config.get("torch_device")
    if isinstance(torch_device, str):
        torch_device = torch_device.strip() or None

    vocoder_device = zipvoice_config.get("vocoder_device", "cpu")
    if isinstance(vocoder_device, str):
        vocoder_device = vocoder_device.strip() or "cpu"

    kwargs: Dict[str, Any] = {
        "model_name": model_name,
        "backend": backend,
        "onnx_int8": bool(zipvoice_config.get("onnx_int8", False)),
        "providers": providers,
        "model_dir": _resolve_path_candidate(zipvoice_config.get("model_dir")),
        "torch_checkpoint": _resolve_path_candidate(zipvoice_config.get("torch_checkpoint")),
        "torch_device": torch_device,
        "vocoder_device": vocoder_device,
        "speed": _clean_float(zipvoice_config, "speed", 1.0) or 1.0,
        "guidance_scale": _clean_float(zipvoice_config, "guidance_scale", None),
        "num_step": _clean_int(zipvoice_config, "num_step", None),
        "target_rms": _clean_float(zipvoice_config, "target_rms", 0.1) or 0.1,
        "t_shift": _clean_float(zipvoice_config, "t_shift", 1.0) or 1.0,
        "remove_long_sil": bool(zipvoice_config.get("remove_long_sil", False)),
        "max_total_seconds": _clean_float(zipvoice_config, "max_total_seconds", 25.0) or 25.0,
        "num_thread": _clean_int(zipvoice_config, "num_thread", 6) or 6,
    }

    return kwargs


def get_zipvoice_python(project_root: Optional[Path] = None) -> Optional[Path]:
    """Locate the Python executable for the ZipVoice virtual environment."""

    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    venv_path = root / ZIPVOICE_VENV_NAME
    if os.name == "nt":
        python_path = venv_path / "Scripts" / "python.exe"
    else:  # pragma: no cover - non-Windows environments
        python_path = venv_path / "bin" / "python"
    if not python_path.is_file():
        return None
    return python_path


def _read_wav_file(path: Path) -> Tuple[np.ndarray, int]:
    """Load a mono WAV file and return float32 samples with the sample rate."""

    with wave.open(str(path), "rb") as wav_file:
        sample_width = wav_file.getsampwidth()
        channels = wav_file.getnchannels()
        if sample_width != 2 or channels != 1:
            raise RuntimeError("ZipVoice output must be mono 16-bit PCM audio.")
        sample_rate = wav_file.getframerate()
        frames = wav_file.readframes(wav_file.getnframes())

    pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / np.iinfo(np.int16).max
    return pcm, sample_rate


def synthesize_with_subprocess(
    text: str,
    zipvoice_config: Mapping[str, Any],
    prompt: ZipVoicePrompt,
    *,
    project_root: Optional[Path] = None,
    timeout: Optional[float] = None,
) -> Tuple[np.ndarray, int]:
    """Run ZipVoice synthesis in the dedicated virtual environment."""

    root = Path(project_root) if project_root else Path(__file__).resolve().parents[1]
    python_path = get_zipvoice_python(root)
    if python_path is None:
        raise FileNotFoundError(
            f"ZipVoice virtual environment not found at {root / ZIPVOICE_VENV_NAME}."
        )

    session_kwargs = build_session_kwargs(zipvoice_config)
    payload: Dict[str, Any] = {
        "text": text,
        "session": session_kwargs,
        "prompt": {
            "wav_path": prompt.wav_path,
            "prompt_text": prompt.prompt_text,
        },
    }

    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUNBUFFERED", "1")
    existing_path = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([str(root), existing_path]) if existing_path else str(root)

    command = [
        str(python_path),
        "-m",
        "zipvoice_tts.subprocess_synth",
    ]

    timeout = timeout or DEFAULT_TIMEOUT_SECONDS

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        spec_path = temp_path / "zipvoice_spec.json"
        output_path = temp_path / "zipvoice_output.wav"
        spec_path.write_text(json.dumps(payload), encoding="utf-8")

        run_args = command + ["--spec", str(spec_path), "--output", str(output_path)]
        result = subprocess.run(
            run_args,
            capture_output=True,
            text=True,
            env=env,
            cwd=str(root),
            timeout=timeout,
            check=False,
        )

        if result.returncode != 0:
            stderr = result.stderr.strip()
            stdout = result.stdout.strip()
            raise RuntimeError(
                "ZipVoice subprocess failed "
                f"(exit code {result.returncode}). STDOUT: {stdout or '<empty>'}. STDERR: {stderr or '<empty>'}"
            )

        if not output_path.is_file():
            raise RuntimeError("ZipVoice subprocess completed but did not produce audio output.")

        audio, sample_rate = _read_wav_file(output_path)

    return audio, sample_rate


__all__ = [
    "ZIPVOICE_VENV_NAME",
    "build_session_kwargs",
    "get_zipvoice_python",
    "synthesize_with_subprocess",
]
