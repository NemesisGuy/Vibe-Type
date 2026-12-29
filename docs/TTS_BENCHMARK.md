# TTS Benchmark: Pocket TTS (ONNX) vs NeuTTS Mini 1 (2026-12-29)

Synthesis speed/memory only — **not** a quality comparison (listen to both).
Machine: 12 logical CPUs, Windows, engines at defaults (Pocket: INT8 ONNX, alba, temp 0.7; NeuTTS: Q8_0 GGUF, amelia, seed 0).
Each engine measured in a fresh subprocess (cold load). RTF = synth wall time / audio seconds (lower is faster; <1.0 = faster than realtime).

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| Model load (cold) | 2.87 s | 0.52 s |
| Peak working set | - MB | - MB |

## Short text (4.0s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.15 s | 0.08 s |
| Batch synth (median) | 1.65 s | 0.49 s |
| Batch RTF | 0.412 | 0.114 |
| Streaming RTF | 0.765 | 0.111 |
| Pocket grouped first group (1 sentence) | 1.52 s for 3.7 s audio | — |

## Medium text (14.8s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.14 s | 0.20 s |
| Batch synth (median) | 6.86 s | 2.32 s |
| Batch RTF | 0.535 | 0.138 |
| Streaming RTF | 0.576 | 0.224 |
| Pocket grouped first group (1 sentence) | 1.59 s for 3.4 s audio | — |

## Long text (29.36s audio)

| Metric | Pocket TTS (ONNX) | NeuTTS Mini 1 (native) |
|---|---|---|
| First audio (streaming, warm) | 0.21 s | 0.22 s |
| Batch synth (median) | 15.89 s | 4.48 s |
| Batch RTF | 0.541 | 0.151 |
| Streaming RTF | 0.561 | 0.133 |
| Pocket grouped first group (1 sentence) | 1.85 s for 3.6 s audio | — |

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
        "stream_first_chunk_s": 0.154,
        "stream_total_s": 2.632,
        "stream_audio_s": 3.44,
        "stream_rtf": 0.765,
        "batch_median_s": 1.647,
        "batch_audio_s": 4.0,
        "batch_rtf": 0.412,
        "grouped_first_group_s": 1.525,
        "grouped_first_audio_s": 3.68
      },
      "medium": {
        "stream_first_chunk_s": 0.14,
        "stream_total_s": 8.114,
        "stream_audio_s": 14.08,
        "stream_rtf": 0.576,
        "batch_median_s": 6.858,
        "batch_audio_s": 14.8,
        "batch_rtf": 0.535,
        "grouped_first_group_s": 1.588,
        "grouped_first_audio_s": 3.36
      },
      "long": {
        "stream_first_chunk_s": 0.213,
        "stream_total_s": 17.224,
        "stream_audio_s": 30.72,
        "stream_rtf": 0.561,
        "batch_median_s": 15.887,
        "batch_audio_s": 29.36,
        "batch_rtf": 0.541,
        "grouped_first_group_s": 1.853,
        "grouped_first_audio_s": 3.6
      }
    },
    "load_s": 2.872,
    "peak_working_set_mb": null
  },
  "neutts": {
    "engine": "neutts",
    "cpu_count": 12,
    "texts": {
      "short": {
        "stream_first_chunk_s": 0.08,
        "stream_total_s": 0.476,
        "stream_audio_s": 4.28,
        "stream_rtf": 0.111,
        "batch_median_s": 0.489,
        "batch_audio_s": 4.28,
        "batch_rtf": 0.114
      },
      "medium": {
        "stream_first_chunk_s": 0.198,
        "stream_total_s": 3.769,
        "stream_audio_s": 16.84,
        "stream_rtf": 0.224,
        "batch_median_s": 2.322,
        "batch_audio_s": 16.84,
        "batch_rtf": 0.138
      },
      "long": {
        "stream_first_chunk_s": 0.219,
        "stream_total_s": 3.963,
        "stream_audio_s": 29.72,
        "stream_rtf": 0.133,
        "batch_median_s": 4.482,
        "batch_audio_s": 29.72,
        "batch_rtf": 0.151
      }
    },
    "load_s": 0.129,
    "model_open_s": 0.388,
    "peak_working_set_mb": null
  }
}
```
