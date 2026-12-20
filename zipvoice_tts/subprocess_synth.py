"""Entry point for running ZipVoice synthesis in a subprocess."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import wave
from pathlib import Path
from typing import Any, Dict, Iterable, List

import numpy as np

from zipvoice_tts import ZipVoiceStreamingSession

logger = logging.getLogger(__name__)


def _build_argument_parser() -> argparse.ArgumentParser:
    """Return the CLI parser for the subprocess runner."""

    parser = argparse.ArgumentParser(description="ZipVoice subprocess synthesiser")
    parser.add_argument("--spec", required=True, help="Path to the JSON spec describing the session")
    parser.add_argument("--output", required=True, help="Destination WAV file for the generated audio")
    parser.add_argument(
        "--log-level",
        default="INFO",
        help="Python logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    return parser


def _load_spec(path: Path) -> Dict[str, Any]:
    """Load the synthesis specification from the JSON document."""

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:  # pragma: no cover - defensive logging
        raise SystemExit(f"Invalid JSON spec: {exc}")


def _write_wav(path: Path, samples: Iterable[np.ndarray], sample_rate: int) -> None:
    """Write 16-bit mono PCM data to the specified path."""

    concatenated: List[np.ndarray] = []
    for chunk in samples:
        concatenated.append(chunk)
    if not concatenated:
        raise RuntimeError("ZipVoice produced no audio chunks for the requested text")

    merged = np.concatenate(concatenated)
    merged = np.clip(merged, -1.0, 1.0)
    pcm16 = (merged * np.iinfo(np.int16).max).astype(np.int16)

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm16.tobytes())


def main(argv: Iterable[str] | None = None) -> int:
    """Execute ZipVoice synthesis based on the provided specification."""

    parser = _build_argument_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="[%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )

    spec_path = Path(args.spec)
    output_path = Path(args.output)

    spec = _load_spec(spec_path)
    session_kwargs = spec.get("session", {})
    prompt = spec.get("prompt", {})
    text = spec.get("text", "")

    if not text:
        raise SystemExit("ZipVoice spec must include non-empty text")

    prompt_wav = prompt.get("wav_path")
    prompt_text = prompt.get("prompt_text")
    if not prompt_wav or not prompt_text:
        raise SystemExit("ZipVoice prompt definition is incomplete")

    logger.info("Starting ZipVoice synthesis (backend=%s)", session_kwargs.get("backend", "onnx"))

    session = ZipVoiceStreamingSession(**session_kwargs)
    try:
        session.prepare_prompt(prompt_wav, prompt_text)
        audio_chunks: List[np.ndarray] = []
        for chunk in session.synthesize_text(text):
            audio_chunks.append(chunk.audio.numpy().astype(np.float32))
        _write_wav(output_path, audio_chunks, session.sampling_rate)
    finally:
        session.close()

    logger.info("ZipVoice subprocess produced %s", output_path)
    print(json.dumps({"status": "ok", "sample_rate": session.sampling_rate}))
    return 0


if __name__ == "__main__":  # pragma: no cover - entrypoint
    sys.exit(main())
