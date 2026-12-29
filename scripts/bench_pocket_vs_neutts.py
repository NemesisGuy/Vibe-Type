# scripts/bench_pocket_vs_neutts.py
"""Head-to-head benchmark: Pocket TTS (ONNX bundle) vs NeuTTS Mini 1 (native GGUF).

Each engine runs in its own subprocess (true cold model load + clean memory
numbers), reports JSON on the last stdout line prefixed BENCH_JSON:. The
orchestrator (no --engine arg) runs both children, prints a comparison table,
and writes docs/TTS_BENCHMARK.md.

    .venv\\Scripts\\python.exe scripts\\bench_pocket_vs_neutts.py

Methodology notes:
- Pocket: KevinAHM ONNX bundle, alba voice, runtime defaults (INT8, CPU,
  temperature 0.7). Streaming = runtime frame stream; batch = generate().
- NeuTTS: official neutts.dll engine, amelia voice, seed=0 (deterministic),
  n_threads=0 (engine auto-picks). Streaming first-chunk timed via the
  engine audio callback (our synthesize_stream buffers then yields, so the
  callback timestamp is the true first-audio time).
- This measures synthesis speed/memory only, NOT audio quality.
"""
import json
import os
import subprocess
import sys
import time

TEXTS = {
    "short": "The quick brown fox jumps over the lazy dog near the river bank today.",
    "medium": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice with Parakeet and speaks results back with neural text to speech. "
        "Everything runs on your own machine without sending audio to the cloud. "
        "The tray icon keeps it out of the way until you need it."
    ),
    "long": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice with Parakeet and speaks results back with neural text to speech. "
        "Everything runs on your own machine without sending audio to the cloud. "
        "The tray icon keeps it out of the way until you need it. "
        "You can dictate into any application with a single hotkey press. "
        "Read aloud works on selected text or clipboard contents anywhere on screen. "
        "All settings live in one configuration file stored on your own disk. "
        "Nothing leaves this computer unless you explicitly enable a cloud provider."
    ),
}

REPEATS = {"short": 3, "medium": 3, "long": 1}


def peak_working_set_mb():
    try:
        import ctypes

        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PMC()
        counters.cb = ctypes.sizeof(PMC)
        ok = ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        )
        return round(counters.PeakWorkingSetSize / 1048576, 1) if ok else None
    except Exception:
        return None


def _median(values):
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def _bench_engine(engine):
    """Run inside the child process for `engine`; returns a results dict."""
    results = {"engine": engine, "cpu_count": os.cpu_count(), "texts": {}}

    if engine == "pocket":
        from core.pocket_onnx_engine import (
            _get_runtime, synthesize_with_bundle, synthesize_sentence_groups,
            synthesize_stream,
        )
        t0 = time.time()
        _get_runtime()
        results["load_s"] = round(time.time() - t0, 3)
        # Warmup (untimed): first synth pays voice-state prep etc.
        synthesize_with_bundle(TEXTS["short"], "alba")

        for name, text in TEXTS.items():
            r = {}
            t0 = time.time()
            gen = synthesize_stream(text, "alba")
            first = None
            total = 0
            sr = 24000
            for chunk, sr in gen:
                if first is None:
                    first = time.time() - t0
                total += len(chunk)
            r["stream_first_chunk_s"] = round(first, 3) if first is not None else None
            r["stream_total_s"] = round(time.time() - t0, 3)
            r["stream_audio_s"] = round(total / sr, 2)
            r["stream_rtf"] = round(r["stream_total_s"] / r["stream_audio_s"], 3) if total else None

            times = []
            audio_s = None
            for _ in range(REPEATS[name]):
                t0 = time.time()
                samples, sr = synthesize_with_bundle(text, "alba")
                times.append(time.time() - t0)
                audio_s = len(samples) / sr
            r["batch_median_s"] = round(_median(times), 3)
            r["batch_audio_s"] = round(audio_s, 2)
            r["batch_rtf"] = round(times[len(times) // 2] / audio_s, 3) if audio_s else None

            gen = synthesize_sentence_groups(text, "alba")
            t0 = time.time()
            first_group, gsr = next(gen)
            r["grouped_first_group_s"] = round(time.time() - t0, 3)
            r["grouped_first_audio_s"] = round(len(first_group) / gsr, 2)
            gen.close()
            results["texts"][name] = r

    elif engine == "neutts":
        from core.neutts_engine import _get_model, _load_lib, synthesize, synthesize_stream
        t0 = time.time()
        _load_lib()
        results["load_s"] = round(time.time() - t0, 3)
        t0 = time.time()
        _get_model()
        results["model_open_s"] = round(time.time() - t0, 3)
        synthesize(TEXTS["short"], "amelia")  # warmup

        for name, text in TEXTS.items():
            r = {}
            first_hit = []

            def on_chunk():
                if not first_hit:
                    first_hit.append(time.time() - t0)
                return False

            t0 = time.time()
            total = 0
            sr = 24000
            for chunk, sr in synthesize_stream(text, "amelia", on_chunk=on_chunk):
                total += len(chunk)
            r["stream_first_chunk_s"] = round(first_hit[0], 3) if first_hit else None
            r["stream_total_s"] = round(time.time() - t0, 3)
            r["stream_audio_s"] = round(total / sr, 2)
            r["stream_rtf"] = round(r["stream_total_s"] / r["stream_audio_s"], 3) if total else None

            times = []
            audio_s = None
            for _ in range(REPEATS[name]):
                t0 = time.time()
                samples, sr = synthesize(text, "amelia")
                times.append(time.time() - t0)
                audio_s = len(samples) / sr
            r["batch_median_s"] = round(_median(times), 3)
            r["batch_audio_s"] = round(audio_s, 2)
            r["batch_rtf"] = round(r["batch_median_s"] / audio_s, 3) if audio_s else None
            results["texts"][name] = r
    else:
        raise ValueError(f"unknown engine: {engine}")

    results["peak_working_set_mb"] = peak_working_set_mb()
    return results


def _run_child(engine):
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = repo_root
    proc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--engine", engine],
        cwd=repo_root, env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=1200,
    )
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith("BENCH_JSON:"):
            return json.loads(line[len("BENCH_JSON:"):])
    raise RuntimeError(
        f"{engine} child produced no BENCH_JSON.\nSTDOUT:\n{proc.stdout[-2000:]}\nSTDERR:\n{proc.stderr[-2000:]}"
    )


def _fmt(value, digits=2):
    return "-" if value is None else f"{value:.{digits}f}"


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--engine":
        results = _bench_engine(sys.argv[2])
        print("BENCH_JSON:" + json.dumps(results))
        return

    print("Benchmarking Pocket TTS (ONNX) and NeuTTS Mini 1 (native GGUF)...", flush=True)
    pocket = _run_child("pocket")
    print("Pocket done. Benchmarking NeuTTS Mini 1...", flush=True)
    neutts = _run_child("neutts")

    date = time.strftime("%Y-%m-%d")
    lines = [
        f"# TTS Benchmark: Pocket TTS (ONNX) vs NeuTTS Mini 1 ({date})",
        "",
        "Synthesis speed/memory only — **not** a quality comparison (listen to both).",
        f"Machine: {pocket.get('cpu_count')} logical CPUs, Windows, engines at defaults "
        "(Pocket: INT8 ONNX, alba, temp 0.7; NeuTTS: Q8_0 GGUF, amelia, seed 0).",
        "Each engine measured in a fresh subprocess (cold load). RTF = synth wall time / audio seconds "
        "(lower is faster; <1.0 = faster than realtime).",
        "",
        "| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |",
        "|---|---|---|",
        f"| Model load (cold) | {_fmt(pocket['load_s'], 2)} s | {_fmt(neutts['load_s'] + neutts.get('model_open_s', 0), 2)} s |",
        f"| Peak working set | {_fmt(pocket['peak_working_set_mb'], 0)} MB | {_fmt(neutts['peak_working_set_mb'], 0)} MB |",
        "",
    ]
    for text_name in ("short", "medium", "long"):
        p = pocket["texts"][text_name]
        n = neutts["texts"][text_name]
        lines += [
            f"## {text_name.capitalize()} text ({p['batch_audio_s']}s audio)",
            "",
            "| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |",
            "|---|---|---|",
            f"| First audio (streaming, warm) | {_fmt(p['stream_first_chunk_s'], 2)} s | {_fmt(n['stream_first_chunk_s'], 2)} s |",
            f"| Batch synth (median) | {_fmt(p['batch_median_s'], 2)} s | {_fmt(n['batch_median_s'], 2)} s |",
            f"| Batch RTF | {_fmt(p['batch_rtf'], 3)} | {_fmt(n['batch_rtf'], 3)} |",
            f"| Streaming RTF | {_fmt(p['stream_rtf'], 3)} | {_fmt(n['stream_rtf'], 3)} |",
        ]
        if "grouped_first_group_s" in p:
            lines.append(
                f"| Pocket grouped first group (1 sentence) | {_fmt(p['grouped_first_group_s'], 2)} s for {_fmt(p['grouped_first_audio_s'], 1)} s audio | — |"
            )
        lines.append("")

    lines += [
        "## Notes",
        "",
        "- NeuTTS batch RTF benefits from a fully-native C++ decode loop with no Python-per-chunk overhead.",
        "- Pocket batch uses ONNX Runtime with fixed-size KV state (see core/pocket_onnx_runtime.py); "
        "streaming first chunk is its latency strength, grouped mode trades a slower first group for gapless playback.",
        "- Raw JSON results are reproducible by re-running `scripts/bench_pocket_vs_neutts.py`.",
        "",
        "```json",
        json.dumps({"pocket": pocket, "neutts": neutts}, indent=2),
        "```",
        "",
    ]
    doc = "\n".join(lines)
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "docs", "TTS_BENCHMARK.md")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)
    print(doc)
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
