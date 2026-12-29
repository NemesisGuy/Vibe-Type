# scripts/bench_both_warm.py
"""Both engines warm in ONE process (as in the running app): steady-state speed + memory.

Answers: once Pocket and NeuTTS are both loaded and resident, who is faster
per utterance, and what does holding both cost in RAM?

    .venv\\Scripts\\python.exe scripts\\bench_both_warm.py
"""
import os
import sys
import time

TEXTS = {
    "short": "The quick brown fox jumps over the lazy dog near the river bank today.",
    "medium": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice with Parakeet and speaks results back with neural text to speech. "
        "Everything runs on your own machine without sending audio to the cloud."
    ),
    "long": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice with Parakeet and speaks results back with neural text to speech. "
        "Everything runs on your own machine without sending audio to the cloud. "
        "The tray icon keeps it out of the way until you need it. "
        "You can dictate into any application with a single hotkey press. "
        "All settings live in one configuration file stored on your own disk."
    ),
}


def mem_snapshot(label):
    try:
        import psutil
        info = psutil.Process().memory_info()
        peak = getattr(info, "peak_wset", info.rss)
        print(f"[{label}] RSS {info.rss/1048576:.0f} MB, peak {peak/1048576:.0f} MB", flush=True)
        return info.rss / 1048576, peak / 1048576
    except Exception as e:
        print(f"[{label}] memory unavailable: {e}", flush=True)
        return None, None


def bench(make_fn, label):
    print(f"\n== {label} ==", flush=True)
    synth = make_fn()
    for name, text in TEXTS.items():
        # warmup
        samples, sr = synth(text)
        times = []
        audio_s = len(samples) / sr
        for _ in range(3):
            t0 = time.time()
            samples, sr = synth(text)
            times.append(time.time() - t0)
        times.sort()
        med = times[1]
        print(f"  {name:7s} audio {audio_s:5.1f}s  median {med:.2f}s  RTF {med/audio_s:.3f}", flush=True)


def main():
    print("Loading BOTH engines into one process (app-like steady state)...", flush=True)
    mem_snapshot("python start")

    from core.pocket_onnx_engine import _get_runtime as pocket_load, synthesize_with_bundle
    from core.neutts_engine import _load_lib, _get_model, synthesize as neutts_synthesize

    t0 = time.time(); pocket_load(); print(f"Pocket loaded in {time.time()-t0:.2f}s", flush=True)
    mem_snapshot("pocket loaded")

    t0 = time.time(); _load_lib(); _get_model(); print(f"NeuTTS loaded in {time.time()-t0:.2f}s", flush=True)
    mem_snapshot("both loaded")

    bench(lambda: (lambda t: synthesize_with_bundle(t, "alba")), "Pocket ONNX (alba, warm)")
    mem_snapshot("after pocket bench")

    bench(lambda: (lambda t: neutts_synthesize(t, "amelia", seed=0)), "NeuTTS Mini 1 (amelia, warm)")
    rss, peak = mem_snapshot("both warm, final")

    print("\n--- SUMMARY ---", flush=True)
    print(f"Both engines resident: RSS {rss:.0f} MB, peak {peak:.0f} MB (includes Python + all other imports).", flush=True)
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench_outputs")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "both_warm.txt"), "w", encoding="utf-8") as f:
        f.write(f"Both-warm steady state (see console log) RSS={rss:.0f}MB peak={peak:.0f}MB\n")
        f.write("Full per-text timings are in the terminal output of scripts/bench_both_warm.py\n")


if __name__ == "__main__":
    main()
