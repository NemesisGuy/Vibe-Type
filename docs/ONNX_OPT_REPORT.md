# NeuTTS ONNX optimisation report (semantics-preserving pass)

Branch: `onnx-opt` (VibeType only — upstream PR neuphonic/neutts#147 untouched).
Constraint: no architecture/attention changes, no approximation beyond existing
INT8 quantisation, native engine remains the reference. Every optimisation
benchmarked independently (`scripts/bench_onnx_opt.py`, voice `bricktop_4s`
local only, seed 0, frozen baseline waveforms in gitignored `bench_outputs/`).

## Headline result

| config | short wall | medium wall | short RTF | medium RTF | peak RSS |
|---|---|---|---|---|---|
| baseline (single-step) | 12.88 s | 26.17 s | 2.64 | 1.91 | 2820 MB |
| + IO-binding | 11.70 s | 25.14 s | 2.40 | 1.84 | 2717 MB |
| + dual batched step | 8.58 s | 16.13 s | 1.76 | 1.33 | 3212 MB |
| dual + 4 threads | **7.87 s** | **14.43 s** | **1.61** | **1.19** | 3145 MB |

Combined best vs baseline: **1.64× (short) / 1.81× (medium)**. Still far from
native (RTF ~0.13) — the remaining cost is structural: a stateless graph call
per generated position is launch-overhead-bound (~35 ms/call, position-
independent per ORT profiling). No semantics-preserving change removes that;
windowed attention would, and remains out of scope without separate approval.

Case texts: short = 1 sentence (~4.9 s audio), medium = 3 sentences
(12–14 s audio). TTFA proxy (first-sentence synth latency): 9.51 s → 5.45 s.

## Optimisations tested, independently

### 1. IO-binding with persistent KV buffers (`VIBETYPE_NEUTTS_IO_BINDING=1`)
Binds `k_cache`/`v_cache` inputs and outputs to the same numpy buffers by
pointer (this ORT 1.20 build needs the explicit
`bind_input(name, "cpu", 0, dtype, shape, ptr)` form). **Bit-exact parity**
(SNR ∞, corr 1.0000 vs frozen baseline). Gain: 1.10× short / 1.04× medium —
the per-call numpy copies were not the bottleneck. Kept env-gated; only
applies to the single-step fallback path now that dual is default.

### 2. Thread sweep
Single-step path: t2 best (short 10.97 s), t1 ≈ t2, t6 worse (12.33/30.09 s,
oversubscription). Batched dual path: t4 best (7.87/14.43 s), t1 slower decode.
Runtime default is now `min(4, cpu_count)`, env-overridable.

### 3. Dual-branch batched step graph (the win)
One graph advances both c and v branches (branches as batch dim 2, per-branch
positions, causal mask instead of slicing). Micro-bench: **22.6 ms per dual
call vs 63.8 ms for two single calls (2.8×)**.

Verification:
- fp32 batched graph vs fp32 single graph: **bit-exact (max|diff| 0.0)** on z
  and both KV outputs, both branches, differing positions.
- INT8 vs INT8: z diffs 0.14–0.34 — same order as INT8-vs-fp32 quantisation
  noise (batched GEMM tiling). Waveform SNR vs frozen baseline is low
  (1.5 / −2.7 dB) because small numeric diffs flip some Gumbel duration draws;
  audio lengths stay sane (4.9 s; 12.2 vs 13.7 s).
- ASR (whisper-tiny via `core.transcription`): dual-batched medium transcript
  is **verbatim-identical** to baseline and to source text. Both WAVs played
  live for listening comparison.

Rejected variants (kept out): the naive two-call dual export produced a wrong
v-branch (TorchScript CSE aliased `pos`); `dynamo_export` was also wrong on
both branches. The batched formulation avoids both. Graph:
`models/neutts_onnx/backbone_dualstep_cap1024_int8.onnx` (65 MB), loaded
optionally at runtime (`VIBETYPE_NEUTTS_DUAL=0` disables), cap-checked
against the step graph, clean fallback.

### 4. ORT graph optimisation levels
ALL/BASIC/EXTENDED/DISABLE measured 33–40 ms/call — within noise. No change.

### 5. Prefill (measured, not pursued)
Batch prefill is 0.81 s of 12.46 s generation (medium, dual path, 2 calls).
A dual-batched prefill could save ~0.4 s (~3%) but needs masked-prefill
export work; deferred as low-value/high-risk vs the step win.

### 6. KV cache right-sizing
State tensors are fixed by graph shape (cap 1024). A smaller-cap graph would
shrink copies but risks overflow on long utterances (~740 positions at 30 s)
for a few percent — rejected.

## Costs / caveats

- Peak RSS rises ~2820 → ~3145 MB with dual loaded (both step and dual
  sessions stay resident; `run_elems` prefill-fallback uses single-step).
- Repeats are small (1–2 medians); treat ±5 % as noise. CPU utilisation:
  ~1.0 core at t1, ~4.2 effective cores at t4 (16.13 s medium case).
- INT8 output is not waveform-identical to the single-step INT8 baseline
  (duration draws can differ); fp32 graphs are bit-exact, and ASR/listening
  validation shows no quality regression.
- All changes isolated: env-gated (`VIBETYPE_NEUTTS_DUAL`, `VIBETYPE_NEUTTS_THREADS`,
  `VIBETYPE_NEUTTS_IO_BINDING`), single file touched
  (`core/neutts_onnx_runtime.py`), 168/168 tests pass.
