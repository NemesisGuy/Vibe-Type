# core/pocket_worker.py
"""Pocket TTS worker subprocess entry point (runs in .venv_pocket).

Protocol: JSON lines on stdin/stdout.
  request:  {"id": 1, "text": "...", "voice": "alba" | "path/to/voice.wav" | "path/to/embedding.safetensors", "out": "C:/tmp/out.wav"}
  ready:    {"ready": true, "sample_rate": 24000}
  response: {"id": 1, "ok": true, "path": "...", "sample_rate": 24000, "seconds": 3.2}
  error:    {"id": 1, "ok": false, "error": "..."}

The model is loaded once at startup and kept warm; each request synthesizes
and writes a WAV file, then replies. Runs with the pocket venv's python
(torch + pocket-tts), never in the main VibeType interpreter.
"""
import json
import sys
import wave

import numpy as np


def _load_voice_state(model, voice):
    """Resolve a voice specifier to a model state.

    Accepts: builtin voice name ('alba'), path to a .safetensors embedding,
    or path to a .wav audio prompt (embedding computed on first use).
    """
    from pathlib import Path

    candidate = Path(voice) if voice else None
    if candidate is not None and candidate.exists():
        if candidate.suffix == ".safetensors":
            from safetensors.torch import load_file
            return load_file(str(candidate))
        return model.get_state_for_audio_prompt(str(candidate))
    return model.get_state_for_audio_prompt(voice or "alba")


def _write_wav(path, sample_rate, audio_float32):
    pcm16 = (np.clip(audio_float32, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())


def main():
    from pocket_tts import TTSModel

    model = TTSModel.load_model()
    sample_rate = int(model.sample_rate)
    print(json.dumps({"ready": True, "sample_rate": sample_rate}), flush=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        request_id = None
        try:
            request = json.loads(line)
            request_id = request.get("id")
            text = request.get("text", "")
            out_path = request["out"]
            state = _load_voice_state(model, request.get("voice") or "alba")
            audio = model.generate_audio(state, text)
            audio_np = np.asarray(audio).astype(np.float32)
            if audio_np.ndim > 1:
                audio_np = audio_np.reshape(-1)
            _write_wav(out_path, sample_rate, audio_np)
            seconds = float(audio_np.size) / float(sample_rate) if sample_rate else 0.0
            print(json.dumps({
                "id": request_id, "ok": True, "path": out_path,
                "sample_rate": sample_rate, "seconds": round(seconds, 3),
            }), flush=True)
        except Exception as e:
            print(json.dumps({"id": request_id, "ok": False, "error": str(e)}), flush=True)


if __name__ == "__main__":
    main()
