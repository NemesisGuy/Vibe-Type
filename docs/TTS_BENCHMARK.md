# TTS Benchmark: Pocket TTS (ONNX) vs NeuTTS Mini 1 (2026-12-29)

Synthesis speed/memory only — **not** a quality comparison (listen to both).
Machine: 12 logical CPUs, Windows, engines at defaults (Pocket: INT8 ONNX, alba, temp 0.7; NeuTTS: Q8_0 GGUF, amelia, seed 0).
Each engine measured in a fresh subprocess (cold load). RTF = synth wall time / audio seconds (lower is faster; <1.0 = faster than realtime). Memory = process peak working set (psutil; includes Python + imported libs, same baseline for both).

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| Model load (cold) | 2.87 s | 0.62 s |
| Peak working set (incl. Python) | 787 MB | 317 MB |

## Short text (3.6s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.17 s | 0.07 s |
| Batch synth (median) | 1.82 s | 0.57 s |
| Batch RTF | 0.481 | 0.134 |
| Streaming RTF | 0.773 | 0.105 |
| Pocket grouped first group (1 sentence) | 2.57 s for 3.8 s audio | — |

## Medium text (14.0s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.15 s | 0.31 s |
| Batch synth (median) | 7.49 s | 1.74 s |
| Batch RTF | 0.781 | 0.103 |
| Streaming RTF | 0.687 | 0.168 |
| Pocket grouped first group (1 sentence) | 2.01 s for 3.4 s audio | — |

## Long text (30.08s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.19 s | 0.16 s |
| Batch synth (median) | 15.37 s | 3.95 s |
| Batch RTF | 0.511 | 0.133 |
| Streaming RTF | 1.114 | 0.138 |
| Pocket grouped first group (1 sentence) | 2.03 s for 3.9 s audio | — |

## Notes

- NeuTTS batch RTF benefits from a fully-native C++ decode loop with no Python-per-chunk overhead.
- Pocket batch uses ONNX Runtime with fixed-size KV state (see core/pocket_onnx_runtime.py); streaming first chunk is its latency strength, grouped mode trades a slower first group for gapless playback.
- Raw JSON results are reproducible by re-running `scripts/bench_pocket_vs_neutts.py`.

```json
{
  "pocket": {
    "engine": "pocket",
    "cpu_count": 12,
    "texts": {
      "short": {
        "stream_first_chunk_s": 0.173,
        "stream_total_s": 2.97,
        "stream_audio_s": 3.84,
        "stream_rtf": 0.773,
        "batch_median_s": 1.825,
        "batch_audio_s": 3.6,
        "batch_rtf": 0.481,
        "grouped_first_group_s": 2.566,
        "grouped_first_audio_s": 3.84
      },
      "medium": {
        "stream_first_chunk_s": 0.149,
        "stream_total_s": 9.674,
        "stream_audio_s": 14.08,
        "stream_rtf": 0.687,
        "batch_median_s": 7.488,
        "batch_audio_s": 14.0,
        "batch_rtf": 0.781,
        "grouped_first_group_s": 2.006,
        "grouped_first_audio_s": 3.36
      },
      "long": {
        "stream_first_chunk_s": 0.192,
        "stream_total_s": 33.965,
        "stream_audio_s": 30.48,
        "stream_rtf": 1.114,
        "batch_median_s": 15.372,
        "batch_audio_s": 30.08,
        "batch_rtf": 0.511,
        "grouped_first_group_s": 2.032,
        "grouped_first_audio_s": 3.92
      }
    },
    "load_s": 2.869,
    "peak_working_set_mb": 787.2
  },
  "neutts": {
    "engine": "neutts",
    "cpu_count": 12,
    "texts": {
      "short": {
        "stream_first_chunk_s": 0.075,
        "stream_total_s": 0.451,
        "stream_audio_s": 4.28,
        "stream_rtf": 0.105,
        "batch_median_s": 0.573,
        "batch_audio_s": 4.28,
        "batch_rtf": 0.134
      },
      "medium": {
        "stream_first_chunk_s": 0.307,
        "stream_total_s": 2.834,
        "stream_audio_s": 16.84,
        "stream_rtf": 0.168,
        "batch_median_s": 1.741,
        "batch_audio_s": 16.84,
        "batch_rtf": 0.103
      },
      "long": {
        "stream_first_chunk_s": 0.162,
        "stream_total_s": 4.112,
        "stream_audio_s": 29.72,
        "stream_rtf": 0.138,
        "batch_median_s": 3.948,
        "batch_audio_s": 29.72,
        "batch_rtf": 0.133
      }
    },
    "load_s": 0.175,
    "model_open_s": 0.442,
    "peak_working_set_mb": 317.1
  }
}
```
