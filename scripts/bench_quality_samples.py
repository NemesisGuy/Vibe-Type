# scripts/bench_quality_samples.py
"""Generate matched Pocket vs NeuTTS quality samples into bench_outputs/ (gitignored).

Same sentences through four voices so you can A/B quality by ear:
  pocket_alba, pocket_bricktop (if models/pocket_voices/brick-top exists),
  neutts_amelia, neutts_bricktop (if models/neutts_voices/bricktop_4s exists).

    .venv\\Scripts\\python.exe scripts\\bench_quality_samples.py
"""
import os
import sys
import time
import wave

import numpy as np

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench_outputs")

TEXTS = {
    "short": "The quick brown fox jumps over the lazy dog near the river bank today.",
    "medium": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice and speaks results back with neural text to speech. "
        "Everything runs on your own machine."
    ),
}


def write_wav(path, samples, sample_rate):
    pcm16 = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(os.path.join(OUT_DIR, "pocket"), exist_ok=True)
    os.makedirs(os.path.join(OUT_DIR, "neutts"), exist_ok=True)
    created = []

    # --- Pocket (ONNX) ---
    from core.pocket_onnx_engine import synthesize_with_bundle, pocket_voices_dir
    voices_pocket = [("alba", "alba")]
    if os.path.exists(os.path.join(pocket_voices_dir(), "brick-top.safetensors")):
        voices_pocket.append(("bricktop", os.path.join(pocket_voices_dir(), "brick-top.safetensors")))
    for label, voice in voices_pocket:
        for name, text in TEXTS.items():
            t0 = time.time()
            samples, sr = synthesize_with_bundle(text, voice)
            out = os.path.join(OUT_DIR, "pocket", f"{name}_{label}.wav")
            write_wav(out, samples, sr)
            created.append(f"pocket/{name}_{label}.wav  ({len(samples)/sr:.1f}s, synth {time.time()-t0:.1f}s)")
            print(created[-1], flush=True)

    # --- NeuTTS Mini 1 (native, seed 0 = reproducible) ---
    from core.neutts_engine import synthesize as neutts_synthesize, neutts_voices_dir
    voices_neutts = [("amelia", "amelia")]
    if os.path.exists(os.path.join(neutts_voices_dir(), "bricktop_4s.mtv")):
        voices_neutts.append(("bricktop", "bricktop_4s"))
    for label, voice in voices_neutts:
        for name, text in TEXTS.items():
            t0 = time.time()
            samples, sr = neutts_synthesize(text, voice, seed=0)
            out = os.path.join(OUT_DIR, "neutts", f"{name}_{label}.wav")
            write_wav(out, samples, sr)
            created.append(f"neutts/{name}_{label}.wav  ({len(samples)/sr:.1f}s, synth {time.time()-t0:.1f}s)")
            print(created[-1], flush=True)

    readme = os.path.join(OUT_DIR, "README.txt")
    with open(readme, "w", encoding="utf-8") as f:
        f.write("Pocket (ONNX, alba/bricktop) vs NeuTTS Mini 1 (native, amelia/bricktop) quality samples.\n")
        f.write("Same sentences, same order. Listen and judge quality/robotic-ness yourself.\n\n")
        for line in created:
            f.write(line + "\n")
    print(f"\nSaved {len(created)} samples to {OUT_DIR} (+README.txt)")


if __name__ == "__main__":
    main()
