# Windowed-attention experiment (NeuTTS ONNX step graph)

Branch: `onnx-windowed-attn` (off `onnx-opt`). Question: does limiting backbone
attention to the last W positions speed up the ONNX step graph enough to
justify the semantics change? (Separate approval was required for this —
this branch is that experiment; nothing here is on `dev`/`onnx-opt`.)

## Method

- Exporter variant `scripts/export_backbone_step_window.py` (fork of the
  Phase-3 step exporter): slice start becomes `clamp(pos-W+1, min=0)` instead
  of 0; KV cache layout, positions and RoPE unchanged. W=256, cap 1024,
  exported fp32 then dynamic-INT8 quantized like the production graph.
- Graph correctness: exported ONNX vs torch windowed twin parity
  (z max|diff| 7.5e-04, kv 2e-03 — normal export noise). Window engagement
  verified against the fp32 full-attention graph: **max|diff| = 0.0 at
  pos 100 and 255** (window not binding), 0.153 at pos 600 (binding) — the
  graph does exactly what was intended.
- Runtime selection: `VIBETYPE_NEUTTS_WINDOW=256` (env only; dual graph and
  default `_find` pool exclude windowed graphs). Batch prefill remains
  full-attention (it only writes per-position KV + returns last z; not
  windowed in this experiment).

## Results

Micro (INT8, 2 threads, pos=600): full **39.2 ms/call** vs w256 **39.3 ms/call**.
Attention-slice size does not affect step cost — the call is bound by
per-call weight streaming + kernel-launch overhead over 12 blocks, not by
KV reads (consistent with earlier pos=50 vs pos=500 = identical timing).

End-to-end (single-step INT8 both, `scripts/bench_onnx_opt.py`, seed 0):

| case | full wall | w256 wall | full audio | w256 audio | RTF full → w256 |
|---|---|---|---|---|---|
| short | 12.12 s | 12.94 s | 4.9 s | 5.4 s | 2.48 → 2.41 |
| medium | 27.90 s | 33.11 s | 13.7 s | 15.8 s | 2.04 → 2.10 |

No wall-clock or RTF gain; windowed generation just takes different (longer)
duration draws.

Quality: medium-case windowed audio ASR-transcribes as
*"Vibe type is a local first dictation for voice and speech of speech."*
vs the verbatim source for full attention. With W=256, by mid-utterance the
window has slid past the ~165-position voice prompt and early text, so the
model loses speaker/text context and degenerates. Short-case durations
already shifted (5.4 s vs 4.9 s). A larger window (512+) would delay the
breakage but cannot create speed — micro timings show slice size is free —
so there is no point on the (window, quality, speed) trade-off where
windowing helps *this* architecture.

## Recommendation

**Reject windowed attention for the ONNX runtime.** Speed gain ≈ 0,
quality loss real and grows with utterance length. The only known lever
with a large effect remains reducing *calls* (dual-branch batching,
shipped on `onnx-opt`) or running the native engine.

Artifacts kept for reproducibility: exporter in `scripts/`, env-gated
runtime selection (default off), report here. Windowed graph itself lives
only in the gitignored `models/neutts_onnx/` bundle locally.
