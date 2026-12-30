# Legacy CPU compatibility — NeuTTS ONNX on Xeon E5620 (Westmere, SSE4.2)

Branch: `onnx-legacy-cpu` (off `onnx-opt`). Question: can the ONNX NeuTTS Mini 1
runtime run on a Xeon E5620 (Westmere, 2.53 GHz, 4C/8T, SSE4.2, **no AVX/AVX2/FMA**),
where the native `neutts.dll` (AVX2) cannot run at all?

**Short answer: most likely yes with the stock onnxruntime 1.20.1 wheel** — the
binary contains AVX2/AVX-512 code, but every tier is behind CPUID dispatch with
SSE kernels as defaults (evidence below). This is *source-audited, not yet
hardware-verified*: no E5620 is available in this environment, so §5 gives
extrapolated numbers and §7 the on-hardware validation checklist.
**Do not assume ONNX ⇒ old-CPU compatibility** — that assumption is exactly
what the audit below replaces with evidence.

## 1. ONNX Runtime binary audit (1.20.1 wheel, as installed)

`ort.get_build_info()`: Release, MSVC flags `/O2 /Ob2 /Qspectre …` — **no global
`/arch:AVX2`** (MSVC x64 default baseline is SSE2; upstream only adds a global
arch flag under the opt-in `onnxruntime_USE_AVX2` cmake option,
`cmake/adjust_global_compile_flags.cmake:273-275`, which the wheel build did not set).

Disassembly scan (`llvm-objdump -d`, 2,732,932 instructions in `onnxruntime.dll`):

| pattern | count | meaning |
|---|---|---|
| `%ymm` | 23,200 | AVX/AVX2 vector code present |
| `%zmm` | 20,885 | AVX-512 code present |
| `vfmadd*` | 8,037 | FMA3 code present |
| `%xmm` | 210,591 | SSE code (baseline body) |

`onnxruntime_pybind11_state.pyd` shows the same profile (it statically links
the same libraries). So the wheel is **not** AVX-free — safety depends entirely
on dispatch, audited next.

## 2. Runtime dispatch audit (upstream v1.20.1 source, `onnxruntime/core/mlas/lib/platform.cpp`)

`MLASCPUIDInfo` constructor assigns kernels in tiers, SSE first:

- **Defaults are SSE**: `GemmFloatKernel = MlasGemmFloatKernelSse`,
  `GemmU8S8Dispatch = &MlasGemmU8X8DispatchSse`, conv/pool/softmax SSE kernels
  (platform.cpp:250-287, comment: *"Default to the baseline SSE2 support"*).
- **SSE4.1** (CPUID leaf1 ECX bit19): U8S8 QGEMM dispatch upgraded to SSE4.1
  (platform.cpp:312-314). Westmere has SSE4.2 ⊃ 4.1 ⇒ gets this tier.
- **AVX** (leaf1 ECX bits 27+28) **and OS XSAVE** (XCR0 & 0x6): fp32 GEMM/conv
  AVX kernels (322-351).
- **AVX2+FMA3** (leaf1 ECX bit12 + leaf7 EBX bit5): QGEMM AVX2, SGEMM FMA3 (364-374).
- **AVX-512F** (leaf7 EBX bit16 + XCR0 & 0xE0), **AVX512 core/VNNI**, **AMX**:
  similarly gated (399-458+).

On the E5620 (no AVX bit) none of the AVX tiers can be selected; the SSE
defaults and the SSE4.1 QGEMM dispatch are what execute. Per-file AVX
compile flags exist only inside MLAS (`cmake/onnxruntime_mlas.cmake:161-166`
etc.); no non-MLAS cmake file adds `/arch:AVX*` (searched all `cmake/*.cmake`).
Non-MLAS CPU-EP code (elementwise, LayerNorm glue, Shape/Gather…) is compiled
at the SSE2 baseline. **Residual risk**: any future ORT upgrade must re-run
this audit; third-party wheels (e.g. CUDA builds) were not audited and the
711 MB CUDA provider DLL must not be loaded on legacy (CPU EP only).

Also noted: wheel build flags `WINVER=0x0A00` ⇒ **Windows 10 / Server 2016+**
floor regardless of CPU.

## 3. Graph audit (bundle in `models/neutts_onnx/`)

Opset **17** (software versioning — ORT 1.20 executes it on any CPU tier; not
an ISA constraint). 279 distinct node-op instances across 12 graphs; op types
are all standard CPU-EP ops. Compute routing:

| op class | count | kernel path | Westmere tier |
|---|---|---|---|
| `MatMul` (fp32) | 372 | MLAS SGEMM (`GemmFloatKernel`) | SSE (no AVX ⇒ stays SSE) |
| `MatMulInteger` (INT8) | 130 | MLAS QGEMM U8S8 | **SSE4.1 dispatch** (E5620 qualifies) |
| `Conv` (decoder/encoder) | 28 | MLAS `ConvNchwFloatKernel` | SSE |
| `DynamicQuantizeLinear` | 126 | MLAS quantise kernels | baseline |
| `LayerNormalization`, `Softmax`, `Gather`/`Scatter*`, elementwise | rest | CPU EP / MLAS | SSE2-baseline code |

No operator requires AVX2. The decoder (`minidec_batch`, fp32) and encoder
(fp32) stay fp32 on every tier — they were never INT8-quantisable on CPU EP
(`ConvInteger` unimplemented), independent of ISA.

### INT8 vs FP32 on Westmere

Dev-CPU micro-benchmark (Ryzen 5 3600, step graph, pos=200):
INT8 36.3 ms/call vs FP32 38.8 ms/call @1 thread (−7%); @4 threads 32.4 vs
38.0 ms. The step call is launch/memory-bound (weights streamed per call:
65 MB INT8 vs 117 MB FP32), so INT8's edge is bandwidth, not arithmetic —
that argument *strengthens* on Westmere (lower per-core bandwidth, no VNNI
needed: MLAS SSE4.1 QGEMM uses `pmaddubsw`). DynamicQuantizeLinear overhead on
1-token activations is included in those timings and still wins. **Expect
INT8 ≥ FP32 on E5620 too**, but by a small margin; both graph sets ship, and
`VIBETYPE_NEUTTS_FP32=1` (see §6) selects FP32 for empirical comparison.

## 4. Dev-CPU benchmarks (Ryzen 5 3600, 6C/12T — "modern" reference)

End-to-end (`scripts/bench_onnx_opt.py`, voice bricktop_4s local-only, seed 0):

| config | short wall (4.9 s audio) | medium wall (12–14 s audio) | RTF short/med | peak RSS |
|---|---|---|---|---|
| INT8 dual, 1 thread | 10.92 s | 16.56 s | 2.24 / 1.36 | 3131 MB |
| INT8 dual, 4 threads | 7.87 s | 14.43 s | 1.61 / 1.19 | 3145 MB |
| FP32 single, 1 thread¹ | 23.13 s | 44.38 s | 4.74 / 3.26 | 2638 MB |

¹ FP32 mode has no FP32 prefill graph bundled → per-position stepping
fallback inflates generation. Step-graph micro timings (above) are the fair
FP32-vs-INT8 comparison; exporting an FP32 prefill graph is a follow-up if
legacy FP32 ever becomes the recommendation. FP32-mode output ASR-verified
verbatim.

## 5. E5620 extrapolation (**estimate — no hardware available here**)

Method: dev 1-thread INT8-dual wall × per-core slowdown. Zen2 (AVX2+FMA,
16 fp32 flops/cycle @ ~4.2 GHz boost) vs Westmere (SSE mul+add separate,
8 flops/cycle @ 2.53 GHz): peak-FP32 ratio ≈ 0.30×. But this workload is
launch/memory-bound, not peak-GEMM-bound (threads 1→4 gained only ~10–25%
end-to-end), so the realistic single-core slowdown is **2.2–3.3×**:

| E5620 estimate | short | medium |
|---|---|---|
| 1 thread wall | ~24–36 s | ~36–55 s |
| 4 threads (physical cores) wall | ~19–30 s | ~29–46 s |
| RTF (4 threads) | ~4–6 | ~2.4–3.8 |

Multi-threading helps little beyond 4 threads: generation is a serial
per-token loop; intra-op parallelism only speeds each call slightly, and SMT
siblings share the FPUs. A dual-socket 2×E5620 Xeon (8C/16T) server therefore
behaves like the 4-thread column, not 2× better. Memory: ~3.1 GB peak RSS is
fine for typical E5620 hosts (≥12 GB). Verdict: **functional but slow** —
usable for utility dictation playback with long latency; the native engine
cannot run there at all, so ONNX-at-RTF-3 beats nothing.

**These numbers must be replaced by measurement on real hardware** with
`scripts/bench_onnx_opt.py --threads 1/2/4` (already ISA-agnostic) before any
support claim is made publicly.

## 6. Runtime deliverable on this branch: FP32 graph preference

`VIBETYPE_NEUTTS_FP32=1` makes the runtime prefer FP32 graphs and disables
the INT8 dual-step and INT8 prefill graphs (clean fallback to per-position
FP32 stepping). Default behaviour (INT8-first) is unchanged; newer-hardware
builds are unaffected. Reversible by unsetting the env var.

## 7. Compatibility matrix

| CPU tier | example | stock ORT 1.20.1 wheel | notes |
|---|---|---|---|
| AVX-512 | Skylake-X, Ice Lake | ✅ full speed tiers | current dev class |
| AVX2+FMA3 | Haswell (2013)+, Zen+ | ✅ | **recommended minimum for shipped support** |
| AVX (no AVX2) | Sandy Bridge, Xeon E5-26xx v1 | ✅ AVX tier kernels | slower SGEMM; fine |
| SSE4.2 (no AVX) | **Westmere Xeon E5620**, X56xx | ⚠️ expected ✅ via SSE/SSE4.1 dispatch | audit §1–2; **needs HW validation** (§5) |
| SSE4.1 only | Penryn/Core 2 Quad Yorkfield | ⚠️ expected ✅ | QGEMM dispatch present; speed poor |
| < SSE4.1 | Core 2 Duo (Merom), Athlon | ❌ not supported | MLAS SSE baseline exists but QGEMM/performance untested — excluded |

OS floor for the wheel: Windows 10 / Server 2016+ (build `WINVER=0x0A00`).
Python: ORT 1.20.1 wheels cover CPython 3.9–3.12.

## 8. Recommended ONNX Runtime build configuration

**Option A (recommended first): stock `onnxruntime==1.20.1` CPU wheel.**
Rationale: §1–2 audit. Ship CPU-only (`pip install onnxruntime` still drops
the unused CUDA provider DLLs on disk, but they are never loaded for CPU EP;
a CPU-only wheel variant avoids the 711 MB). Validate on the E5620 (§9);
if it runs, no custom build is needed at all.

**Option B (only if a guarantee without trusting dispatch is required, or
to trim size): build a strictly-SSE ORT from the v1.20.1 tag.**
Build on a modern machine (hours on the E5620 itself; ~1 h on 12 threads) and
copy the wheel over. Recipe sketch:

```
git clone --branch v1.20.1 https://github.com/microsoft/onnxruntime
cd onnxruntime
python tools/ci_build/build.py --config Release --build_shared_lib \
  --parallel 12 --build_wheel --disable_contrib_ops --disable_ml_ops \
  --disable_training --cmake_extra_defines onnxruntime_USE_AVX2=OFF
```

For a hard guarantee (no AVX bytes executed — indeed none present), patch
`cmake/onnxruntime_mlas.cmake` to drop the `avx`/`avx2`/`avx512*` source
groups and remove the corresponding assignment tiers in
`onnxruntime/core/mlas/lib/platform.cpp`, keeping the SSE defaults and the
SSE4.1 QGEMM dispatch. This also shrinks the DLL. Do **not** set
`onnxruntime_USE_AVX*` (global `/arch:AVX2` would break the point of the exercise).

## 9. On-hardware validation checklist (E5620 owner)

1. `pip install onnxruntime==1.20.1`, copy `models/neutts_onnx/` bundle.
2. Smoke: `python -c "import onnxruntime; print(onnxruntime.__version__)"` and
   run one `backbone_step` call — an illegal-instruction crash here would
   falsify §2 (report back; fall to Option B).
3. `scripts/bench_onnx_opt.py --threads 1` and `--threads 4` (both cases) —
   compare against §5 estimates; record RSS (script already samples psutil).
4. Repeat with `VIBETYPE_NEUTTS_FP32=1` for the INT8-vs-FP32 decision.
5. ASR-check one medium synth (transcription must be verbatim) + listen.

## 10. Limitations

- No E5620 (or any pre-AVX CPU) available in the dev environment; §5 is
  extrapolation, and §2's dispatch audit — while source-exact for the shipped
  wheel's version — cannot prove a negative over every code path (e.g. the
  `cpuinfo`-dispatched kernels, which do their own detection by design).
- The 1.20.1 audit must be **re-run for every ORT upgrade** (binary scan +
  platform.cpp tier check are both scripted/cheap).
- FP32 legacy mode lacks an FP32 prefill graph (§4) and the INT8 dual-step
  graph is INT8-only; legacy-best config today is INT8 single/dual per §3.

## 11. Recommended minimum supported CPU

- **Shipped/official floor: Haswell-class AVX2+FMA3** (2013+) — the tier the
  optimised build targets, where RTF ≈ 1.2–1.6 even for ONNX.
- **Legacy/experimental floor: SSE4.2 (Westmere, 2010+)**, stock wheel,
  pending §9 hardware validation. Expect RTF ≈ 3–6 — functional, slow.
- Below SSE4.1: not supported.
