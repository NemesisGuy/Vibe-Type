# NeuTTS Mini 1 → ONNX Port Plan

> Goal: run NeuTTS Mini 1 on ONNX Runtime (CPU, no native DLL, PyInstaller-friendly),
> the same way Pocket TTS runs via the KevinAHM bundle — instead of the current
> `neutts.dll` (GGUF + llama.cpp-style C++ runtime) path.
>
> Status: **planning only — not started.** Current shipping path is the official
> `neutts` wheel (`neutts.dll`) via `core/neutts_engine.py`. This doc exists so the
> port (if we do it) is a deliberate, staged project, not a hack.

## 1. Why port at all? (be honest about the payoff)

| | Native `neutts.dll` (current) | ONNX Runtime (proposed) |
|---|---|---|
| CPU speed | ~0.1 RTF (10× realtime) | Similar or slightly slower; ORT is well-optimized |
| First audio | ~50 ms (phones) / ~0.4 s here | Similar after warmup |
| Dependencies | `neutts` wheel + native DLL (10.7 MB) | `onnxruntime` (already in VibeType for Kokoro/Pocket) |
| PyInstaller | **Painful**: must bundle `neutts.dll` + `neutts-data/` (tokenizer/phonemizer data) + per-OS wheels are py3-none but arch-specific | Clean: `.onnx` files in `models/neutts_onnx/`, same as `models/pocket_onnx/` |
| Cross-platform | Wheel per OS/arch (win_amd64, manylinux, macos arm64) | One set of `.onnx` files everywhere |
| Licence risk | NeuTTS Open License 1.1 — redistribution needs licence text + change notices; gated download (user must accept terms) | **Same licence applies to converted weights** — conversion does not launder it. Still gated-origin; users download originals or we ship-under-licence with notices |
| Effort | Done today (1 session) | **Large**: architecture must be re-implemented/traced; see §3 |

**Verdict up front:** the ONLY strong reasons to port are (a) PyInstaller packaging
simplicity and (b) one less native binary to ship. Speed is already excellent natively.
If neither matters for the release, **don't port** — use the DLL path and move on.
If we do port, this plan is the route.

## 2. What NeuTTS Mini 1 actually is (architecture inventory)

From the HF repo + `neuphonic/neutts` source (verified Dec 2026):

- **Backbone** (`neutts-backbone-q8_0.gguf`, 54 MB, ~37M params on top of decoder):
  llama.cpp-style autoregressive model (`architecture: minitts` in GGUF metadata).
  Input: phonemized/text tokens (per-language front-end + `neutts-data/` assets:
  tokenizer, number/date normalization, espeak-ng-derived phonemizers).
  Output: audio codes at 12 Hz-ish frame rate (Mini 1 streams while generating).
- **Decoder** (`neutts-decoder-q8_0.gguf`, 24.5 MB, ~10.7M params, "SEANet"-style,
  also shipped as CoreML `*-seanet{1,2,4,8,p*}` variants): codes → 24 kHz mono WAV.
- **Voice encoder** (`neutts-voice-encoder-q8_0.gguf`, 49 MB, Apache-2.0, Qwen3-TTS
  encoder): reference audio + transcript → voice conditioning (`.mtv` files).
- **Gated download**: `neuphonic/neutts-mini-1`, NeuTTS Open License 1.1.
  Requires HF account + click-accept. Token fallback: cached `hf auth login`.

The ONNX-able parts are the **decoder** (pure conv net, stateless per chunk — easy)
and possibly the **backbone** (transformer with KV cache — doable but the sampling
loop, EOS handling, and streaming word-timing logic live in their C++ runtime, not
in weights). The **voice encoder** is a Qwen3-TTS component (Apache-2.0) — ONNX
exports exist in the wild for Qwen3-TTS encoders, but Mini 1's exact conditioning
interface is custom.

## 3. Port strategy (three phases, stop at any gate)

### Phase 0 — Feasibility spike (½–1 day, do-this-first)
1. Install `gguf` Python package; dump backbone + decoder GGUF metadata/tensor
   names/shapes. Confirm: are tensors standard (`token_embd`, `blk.*.attn_q`…)
   or custom-named? Custom names = re-implementation, not conversion.
2. Read `runtime/` C++ in `neuphonic/neutts` (backbone forward, sampling,
   streaming, decoder chunking, word timings). Catalogue every non-weight
   behavior that an ONNX driver must re-implement in Python:
   - text normalization per language (numbers/dates/prices — 9 languages!)
   - phonemization (espeak-ng data in `neutts-data/`)
   - tokenization (SentencePiece? BPE?)
   - autoregressive loop + temperature/top-p sampling + seed semantics
   - EOS / 30 s cap / cut-short behavior
   - streaming chunk sizes + word timing emission
   - voice conditioning format (`.mtv` embedding layout)
3. **Gate:** if tensor names are custom AND the C++ logic is >2k lines of
   behavior, stop. Conversion cost > packaging benefit. (Expected outcome:
   likely stop here — see §4.)

### Phase 1 — Decoder-only ONNX (1–2 days) [if Phase 0 passes]
- Dequantize decoder GGUF Q8_0 → fp32 weights (`gguf` pkg → numpy → torch).
- Rebuild the SEANet-style decoder in PyTorch from the C++ source (it's a known
  architecture family: residual conv stacks + upsampling).
- Export `decoder.onnx` (codes in → waveform out), verify bit-close vs native
  on fixed codes (seed-pinned). Quantize INT8 via ORT if size/perf needs it.
- Driver: native backbone (DLL) → ONNX decoder. **Hybrid** — proves the ONNX
  half, keeps native speed for the hard part.
- **Gate:** decoder output SNR vs native ≥ ~40 dB on test codes; RTF ≤ native ×1.5.

### Phase 2 — Backbone ONNX (1–2 weeks) [only if Phase 1 is clean]
- Re-implement backbone forward in PyTorch (transformer + KV cache state inputs,
  mirroring Pocket's `flow_lm_state_manifest` pattern we already ship).
- Export `backbone_prefill.onnx` + `backbone_step.onnx` (state-in/state-out).
- Re-implement in `core/neutts_onnx_runtime.py` (modeled on
  `core/pocket_onnx_runtime.py`): tokenization, sampling loop, EOS, streaming.
- Voice encoder: export separately (`encoder.onnx`, Apache-2.0 part, cleanest IP).
- **Gate:** seed-pinned outputs match native (same seed → near-identical audio,
  small numeric drift OK); first-audio ≤ native ×2; full test suite green.

### Phase 3 — Integration (2–3 days)
- `core/neutts_onnx_engine.py` mirroring `core/pocket_onnx_engine.py`
  (singleton runtime, synth lock, stream + grouped modes, clone support).
- Settings: model download from HF (gated — same accept-terms flow), voice
  dropdown unchanged (`.mtv` → ONNX embedding conversion at clone time).
- PyInstaller spec: add `models/neutts_onnx` datas; drop `neutts.dll` bundling.
- Licence: ship `LICENSE` (NeuTTS Open 1.1) + `THIRD_PARTY_NOTICES.md` entry;
  mark converted files as modified per §4(b). **Do not redistribute weights
  without legal review** — prefer user-downloads-originals model (like Pocket
  torch worker) unless we're confident in the licence terms.

## 4. Honest assessment (read before starting)

- **This is probably a multi-week project, not an afternoon.** The backbone is a
  custom `minitts` arch in a bespoke C++ runtime; unlike Pocket (where KevinAHM
  already did the ONNX export for us), **nobody has published a Mini 1 ONNX** —
  we'd be writing the exporter AND the runtime AND re-implementing 9-language
  text normalization. The text front-end alone (numbers/dates in 9 languages) is
  most of the hidden work.
- **Cheaper alternative that gets 80% of the benefit:** keep the native DLL, but
  make packaging painless — bundle `neutts.dll` + `neutts-data/` via PyInstaller
  `datas` (same pattern as loose `core/pocket_worker.py`), download GGUFs at
  first run (already implemented). No rewrite, full speed.
- **If ONNX is a hard requirement**, scope it as: decoder ONNX now (Phase 1),
  backbone later only on proven need. Don't start Phase 2 without Phase 0's
  tensor/behavior catalogue in hand.

## 5. Risks & open questions

- Seed determinism: upstream guarantees same-seed reproducibility; ONNX float
  drift may break exact-match (acceptable? verify with users).
- `neutts-data/` assets (tokenizers/phonemizers) — licence per-file (ICU,
  jieba, mecab, pypinyin, sentencepiece…): all permissive, but must be copied
  or reimplemented; espeak-ng data is the long pole.
- Japanese dictionary (107 MB Open JTalk) — out of scope for V1; English-only
  ONNX first, other languages later if ever.
- Streaming word timings: nice-to-have; V1 ONNX can skip (batch + grouped modes
  already sound smooth).
- Gated weights + conversion + redistribution: get this right before shipping
  anything. User-downloads-originals is the safe default.

## 6. Decision log

- 2026-12-29: Native DLL path shipped (`core/neutts_engine.py`, ctypes,
  `pip install neutts>=2`). ONNX port documented here; **not started**.
  Revisit only if PyInstaller bundling of the DLL proves painful in practice
  or a community ONNX export appears (check HF `neutts-mini-1` quantizations).
- 2026-12-29 (later): **Phase 0 spike executed** at user's request in fork
  `NemesisGuy/neutts` branch `onnx-port` — see `ONNX_PORT_SPIKE.md` there and
  `docs/PHASE0_INVENTORY.md` here. Verdict: feasible but large (custom
  `minitts` arch, 8,697 lines of core C++ runtime + 9-language text frontend
  to re-implement). Recommended order if proceeding: decoder ONNX first
  (hybrid with native backbone), English-only frontend, backbone last.
  **Not proceeding to Phase 1 without explicit go-ahead** — expected cost
  1–2 weeks for full port vs today's working native engine.
- 2026-12-29 (Phase 1a executed): decoder port **verified vs native**
  (audio SNR 37.5 dB, corr 0.9999 on identical latents; torch↔ONNX parity
  8.8e-07). Harness + exporter live in fork `onnx-port` @ `566d9f7`
  (`onnx_port/`). Bugs found by bisection: overlap-add flatten order,
  stage-upsample reshape order, SiLU-vs-GELU. Next: Phase 1b (English
  frontend tokens) then Phase 2 (backbone) — only on explicit go-ahead.
- 2026-12-29 (Phase 1b executed): SPM model extracted from GGUF →
  **47/47 token-for-token parity** vs native UnigramTokenizer (incl.
  non-ASCII via file-fed harness). Python English frontend ported
  (pipeline + generated tables from upstream `.inc`): **100% (40/40)
  dictation corpus, 92% (59/64) adversarial corpus** vs `neutts_normalise`
  oracle. Known gaps: URL/electronic expansion, ISBN/long-code digit
  grouping, readable-caps dict (MATH), euro-cent conjunction detail.
  Fork `onnx-port` @ `d11bb00`. Phase 2 (backbone) not started.
- 2026-12-29 (Phase 2 executed): backbone torch twin **verified vs native**
  — prefill z SNR 36–40 dB, event logits 139–149 dB given identical z,
  free-running generation identical step count/EOS with final-frame
  corr 0.993. Includes MSVC-exact MT19937_64 replica (MSVC tempering
  t=37 vs canonical t=14 — verified bit-exact). Fork `onnx-port` @
  `e3edae3`. Remaining: Phase 3 ONNX export (prefill/step graphs + flow
  head + voice encoder) and VibeType integration.
- 2026-12-29 (Phase 3 executed): **full ONNX NeuTTS working end-to-end in
  VibeType.** Voice encoder verified (corr 0.989 vs native). Graphs exported
  (step cap1024 + batch prefill seq512 + flow/event heads + decoder +
  encoder), INT8-quantized where CPU EP supports it (conv graphs stay fp32 —
  ConvInteger unsupported). Runtime driver (prefill→ref-gap→grammar step
  loop→decode) ASR-verified identical words vs native. Native remains the
  default (ONNX step graph ~10-25× slower today: per-step KV copies);
  `prefer_onnx` config opts in. VibeType `fad9a6b`, fork `438a58e`.
  Open follow-ups: ONNX speed (state-copy overhead), clone-time timing
  alignment (`voice_make` port), INT8 conv quantization via QOperator,
  bundle download UX in Settings.
- 2026-12-29 (upstream PR): clean `onnx-mini-backend` branch off upstream
  main 2.0.1 submitted as **neuphonic/neutts#147** — additive only
  (`neutts/onnx_mini.py` + runtime/frontend/tables, `tools/export_onnx.py`
  + exporter twins, tests, README; zero `runtime/` changes). Speed-pass
  explicitly deferred (faithfulness first; native remains default).
