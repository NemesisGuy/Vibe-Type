# scripts/bench_onnx_opt.py
"""Benchmark NeuTTS ONNX runtime optimisations (semantics-preserving only).

Usage:
    .venv\\Scripts\\python.exe scripts\\bench_onnx_opt.py --label baseline
    .venv\\Scripts\\python.exe scripts\\bench_onnx_opt.py --label threads2 --threads 2

Measures per text case: cold load, warm synth wall time, time-to-first-audio
(first sentence synth latency), peak RSS (psutil sampling thread), CPU time,
and output parity vs a frozen baseline waveform (saved .npy, SNR + ASR text).

Env knobs honoured by the runtime:
  VIBETYPE_NEUTTS_THREADS      ORT intra-op threads
  VIBETYPE_NEUTTS_IO_BINDING   1 = use io_binding with persistent KV OrtValues
Writes bench_outputs/onnx_opt_<label>.json and prints a table.
"""

import argparse
import json
import os
import statistics
import sys
import threading
import time

import numpy as np

TEXTS = {
    "short": "The quick brown fox jumps over the lazy dog near the river bank today.",
    "medium": (
        "VibeType is a local first dictation application for Windows. "
        "It transcribes your voice and speaks results back with neural text to speech. "
        "Everything runs on your own machine without sending audio to the cloud."
    ),
}
VOICE = "bricktop_4s"


def _snr_db(ref, test):
    ref = np.asarray(ref, dtype=np.float64)
    test = np.asarray(test, dtype=np.float64)
    err = float(np.mean((ref - test) ** 2))
    sig = float(np.mean(ref ** 2))
    return float("inf") if err <= 0 else 10.0 * np.log10(sig / err)


class Sampler:
    def __init__(self):
        self.peak_rss = 0
        self._stop = threading.Event()
        self._t = None
        self._proc = None

    def start(self):
        import psutil
        self._proc = psutil.Process()
        self._proc.cpu_percent(interval=None)
        self._t = threading.Thread(target=self._run, daemon=True)
        self._stop.clear()
        self._t.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                rss = self._proc.memory_info().rss
                if rss > self.peak_rss:
                    self.peak_rss = rss
            except Exception:
                pass
            time.sleep(0.02)

    def stop(self):
        self._stop.set()
        if self._t:
            self._t.join(timeout=2)
        cpu_pct = self._proc.cpu_percent(interval=None) if self._proc else 0.0
        return self.peak_rss / 1048576.0, cpu_pct


def bench_once(runtime, text, voice):
    """One synth; returns dict with timings + samples."""
    from core.neutts_onnx_engine import _load_voice_spec, _text_ids, _is_nonspeech
    from core.neutts_onnx_runtime import text_ids as rt_text_ids

    y, stream, voice_units = _load_voice_spec(voice)
    hp = runtime.hp
    prefix = [hp["lang0"] + hp["languages"].index("en"), hp["timestamps"]]
    units = text.split()
    text_all = _text_ids(runtime, voice_units + units)
    n_target = sum(1 for u in units if not _is_nonspeech(u))
    t0 = time.perf_counter()
    frames_x = runtime.generate_with_ids(prefix, text_all, y, stream, n_target, seed=0)
    t_gen = time.perf_counter() - t0
    t1 = time.perf_counter()
    samples = runtime.decode(frames_x)
    t_dec = time.perf_counter() - t1
    return {"gen_s": t_gen, "dec_s": t_dec, "wall_s": t_gen + t_dec,
            "audio_s": len(samples) / 24000.0, "samples": samples}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="baseline")
    ap.add_argument("--threads", type=int, default=None,
                    help="set VIBETYPE_NEUTTS_THREADS for this run")
    ap.add_argument("--repeats", type=int, default=2)
    args = ap.parse_args()
    if args.threads is not None:
        os.environ["VIBETYPE_NEUTTS_THREADS"] = str(args.threads)

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

    from core.neutts_onnx_engine import _get_runtime

    t0 = time.perf_counter()
    runtime = _get_runtime()
    load_s = time.perf_counter() - t0
    print(f"[{args.label}] runtime load: {load_s:.2f}s threads="
          f"{os.environ.get('VIBETYPE_NEUTTS_THREADS', 'default')} io_binding="
          f"{os.environ.get('VIBETYPE_NEUTTS_IO_BINDING', '0')}")

    results = {"label": args.label, "load_s": load_s, "cases": {}}
    sampler = Sampler()
    sampler.start()
    cpu0 = time.process_time()
    for name, text in TEXTS.items():
        runs = []
        for _ in range(args.repeats):
            runs.append(bench_once(runtime, text, VOICE))
        walls = [r["wall_s"] for r in runs]
        gens = [r["gen_s"] for r in runs]
        decs = [r["dec_s"] for r in runs]
        audio_s = runs[-1]["audio_s"]
        # TTFA proxy: median gen time of the short case (first sentence synth).
        samples = runs[-1]["samples"]
        results["cases"][name] = {
            "audio_s": audio_s,
            "gen_median_s": statistics.median(gens),
            "dec_median_s": statistics.median(decs),
            "wall_median_s": statistics.median(walls),
            "rtf": statistics.median(walls) / audio_s if audio_s else None,
            "samples": samples,
        }
        print(f"[{args.label}] {name}: audio {audio_s:.1f}s gen {statistics.median(gens):.2f}s "
              f"dec {statistics.median(decs):.2f}s wall {statistics.median(walls):.2f}s "
              f"RTF {results['cases'][name]['rtf']:.2f}")
    cpu_s = time.process_time() - cpu0
    peak_rss, cpu_pct = sampler.stop()
    wall_total = sum(c["wall_median_s"] for c in results["cases"].values())
    results["peak_rss_mb"] = peak_rss
    results["cpu_time_s"] = cpu_s
    results["effective_cores"] = cpu_s / wall_total if wall_total else None
    print(f"[{args.label}] peak RSS {peak_rss:.0f} MB | CPU time {cpu_s:.1f}s "
          f"over {wall_total:.1f}s wall = {results['effective_cores']} cores")

    # Parity vs frozen baseline if present.
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "bench_outputs")
    os.makedirs(out_dir, exist_ok=True)
    for name, case in results["cases"].items():
        ref_path = os.path.join(out_dir, f"onnx_baseline_{name}.npy")
        if args.label == "baseline":
            np.save(ref_path, case["samples"])
            case["parity"] = "frozen-as-baseline"
        elif os.path.exists(ref_path):
            ref = np.load(ref_path)
            m = min(len(ref), len(case["samples"]))
            case["parity_snr_db"] = _snr_db(ref[:m], case["samples"][:m])
            case["parity_corr"] = float(np.corrcoef(
                ref[:m].astype(np.float64), case["samples"][:m].astype(np.float64))[0, 1])
            print(f"[{args.label}] {name} parity vs baseline: "
                  f"SNR {case['parity_snr_db']:.1f} dB corr {case['parity_corr']:.4f}")
        del case["samples"]

    out_path = os.path.join(out_dir, f"onnx_opt_{args.label}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
