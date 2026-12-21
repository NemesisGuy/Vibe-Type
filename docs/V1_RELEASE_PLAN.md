# VibeType V1 Release Plan — 2026-12-20

Goal: ship a **V1 public beta** (GitHub prerelease) from the current tree,
with an honest model/licensing story. This document inventories how models
are obtained today, the license position for everything we bundle, and the
remaining release checklist.

## 1. How users get models today (situation)

| Model / engine | Packaged build | From a fresh clone (dev) | Auto-download in app? |
|---|---|---|---|
| Whisper GGUF (tiny/base/small/medium) | Bundled keep-set (~900 MB) | Manual download → `models\whisper\` | **No** — missing model now shows a Settings warning label (Hardware tab) |
| Silero VAD | Bundled | Manual (optional) | No |
| Parakeet TDT GGUF | Bundled (668 MB) | Manual copy, or `speech.exe pull parakeet-tdt-0.6b-v3:q8_0` | Only via that CLI pull (not wired into our UI) |
| RE-USE enhancement GGUF + speech.cpp | Bundled (38 MB + ~60 MB binaries) | Manual (release zip + GGUF) | No |
| whisper.cpp binary | Bundled (`bin\whisper_new\`) | Manual (whisper.cpp release) | No |
| Kokoro ONNX | Bundled (~580 MB) | **Yes** — Settings → Kokoro TTS → Download Models | Yes (existing trigger) |
| Piper voices | Bundled: lessac + ryan only | Import UI (Settings → Models) or manual placement | No (user supplies files; per-voice license is the user's responsibility) |
| ZipVoice | **Not functional packaged** (needs external `.venv_zipvoice`) | Create venv from `requirements-zipvoice.txt`; checkpoint downloads from HF on first use | Partial (checkpoint only) |

**Answer to "do they auto-download on first run?"** — Today: only Kokoro
does. Packaged builds sidestep this by bundling the keep-set. The
release-grade fix is a small **model manager** (roadmap §4): download with
progress + SHA-256 verification, speech.cpp-style, for Whisper/Parakeet/
RE-USE/Silero — then the packaged bundle can shrink to code-only.

## 2. RE-USE pipeline (verified working)

Dictation chain when the checkbox is on (Settings → Audio I/O →
*Clean up audio before transcription*, `audio.enhance_enabled`, currently
**on** in the live config):

```
record (per-session wav) → RE-USE enhance @16 kHz (~0.4× realtime on GTX 1080 Ti)
→ STT (Parakeet by default in current config, else Whisper) → inject
```

Verified live 2026-12-20: enhance of the user's webcam clip took 2.4 s and
Parakeet then transcribed it intelligibly ("Can you hear the words that
I've said?"). If the binary/model is missing, enhancement is skipped with
a log line + Settings shows an "unavailable" note; dictation continues on
raw audio. Evaluation caveat: on synthetic noise RE-USE did not improve
ASR (see `PARAKEET_EVAL.md`); on real far-field recordings it helped
Parakeet. Keep the toggle.

## 3. License inventory (bundled in a release build)

| Component | License | Redistribute in a release? | Obligations |
|---|---|---|---|
| whisper.cpp binary + GGML models | MIT | ✅ | Include copyright notice (THIRD_PARTY_NOTICES.md) |
| speech.cpp binary | MIT | ✅ | Same |
| Parakeet TDT 0.6B v3 Q8_0 GGUF | CC-BY-4.0 (weights) | ✅ | Attribution in notices (done) |
| NemotronLabs RE-USE GGUF | OpenMDW-1.1 (NVIDIA) | ✅ | Retain license text + copyright notices in distribution — copies live in `models/enhance/LICENSE-*.txt` and ship via spec datas. Commercial use permitted by the license; no warranty. |
| Kokoro-82M ONNX | Apache-2.0 | ✅ | Include license/notice (notices file) |
| Silero VAD GGML | MIT | ✅ | Notice |
| Piper voices lessac/ryan | **Per-voice — VERIFY before publishing** | ⚠️ | Check each voice's MODEL_CARD/dataset license on the piper-voices page; only ship voices whose terms allow redistribution. Character/cloned voices (e.g. locally-added `vasco.onnx`) are **excluded from the packaged build** and must never be distributed. |
| ZipVoice | External venv, user-installed | N/A (not bundled) | Checkpoint license applies on download |
| Python deps (torch, onnxruntime, Flask, mcp, …) | OSS per-package (BSD/MIT/Apache) | ✅ | Notices file summarizes; full texts travel with packages |

Git hygiene (done 2026-12-20): no `.onnx`/`.gguf`/Whisper `.bin` was ever
committed; 16 ZipVoice `.pt` voice profiles and old `temp_recording.wav`
**were** in history and have been scrubbed via git-filter-repo + force-push.
`.gitignore` now blocks `zipvoice_tts/profiles/`, `*.pt`, `*.gguf`.
**Do not publish the current `dist\` folder as-is** — it is a local build
artifact; publish only fresh builds from the spec keep-set.

## 4. Release checklist

- [x] Tests green (104 pytest / 101 unittest), packaged smoke verified
- [x] Version single-sourced (`core/version.py` = `1.0.0-beta`), About tab + tray About
- [x] Third-party notices shipped (`THIRD_PARTY_NOTICES.md` in repo + dist)
- [x] History scrubbed (profiles/temp recordings); workflow removed per maintainer request
- [x] **Model downloads in Settings** (2026-12-21): Hardware tab buttons download the
      selected Whisper model, Silero VAD, Parakeet GGUF, and speech.cpp+RE-USE with
      progress + atomic .part→final moves (`core/model_downloads.py`). Packaged builds
      still bundle the keep-set, so this mainly serves dev/fresh-clone installs.
      Remaining: SHA-256 verification against publisher hashes + code-only release asset.
- [ ] **Release asset size** — current dist is 7.65 GB (torch dominates; no first-party
      `import torch`, it arrives transitively). GitHub assets cap at 2 GB/file:
      either split-archives or model-manager-first design (recommended), plus
      investigate a torch-free build with smoke tests as guardrail
- [ ] **Piper voice license verification** for lessac/ryan cards; swap any voice whose
      terms don't allow redistribution
- [ ] **Clean-machine test** — fresh Windows user profile: unzip → launch → dictation
      (Whisper + Parakeet) → each TTS test button → settings save → tray restart
- [ ] **Code signing** (deferrable for a beta; unsigned builds trigger SmartScreen)
- [ ] Tag `v1.0.0-beta.1`, publish GitHub **prerelease** with notes linking this plan
- [ ] README first-run section already documents manual model placement (dev installs)

## 5. Suggested publish sequence

1. ~~Land the model manager~~ — done 2026-12-21: Hardware-tab download buttons
   (Whisper/Silero/Parakeet/RE-USE+speech.cpp) with progress; remaining polish is
   SHA-256 verification against publisher hashes.
2. Rebuild packaged candidate **without** bundled models (code + binaries
   only, ~4–5 GB without torch experiments) and smoke it cold (empty
   `models\`): app must start, show download prompts, and dictate after
   downloads complete.
3. Clean-machine pass on that candidate.
4. Tag `v1.0.0-beta.1`, GitHub prerelease with split assets or external
   model hosting links from the notices file.
5. Known accepted risks for beta: intermittent Kokoro native crash
   (known-bugs §15, faulthandler armed), ZipVoice packaged limitation,
   unsigned binary warnings.

## 6. Pocket TTS replaces ZipVoice as the cloning path (2026-12-21)

ZipVoice needed its own venv solely because its stack pins numpy<2 (plus
lhotse etc.) — a 5.6 GB side environment that cannot ship in the packaged
build. **Pocket TTS** (Kyutai, `pocket-tts` on PyPI) was evaluated as the
successor:

- Runs on **numpy 2.x + torch** (still torch-based — latest pip resolution
  pulls torch 2.16, so it stays out of the main venv; instead it runs as a
  **persistent worker subprocess** in `.venv_pocket`, created from the
  Pocket TTS tab's Install button).
- Live spike (this machine): cold synth 16.6 s for 5.3 s audio (incl.
  gated-weight download), warm synth **1.8 s for 3.2 s audio** on CPU —
  far faster than ZipVoice's per-call cold subprocess (~20 s+).
- Weights are **HF-gated** (`kyutai/pocket-tts`, CC-BY-4.0 + gated terms):
  users download them with their own HF token (Settings → Pocket TTS →
  HF Token, encrypted at rest). Weights are **not bundled** in releases.
- Voice cloning: builtin voices plus user embeddings/prompts placed in
  `models\pocket_voices\` (.safetensors) or .wav prompts — same local-only
  distribution rule as Piper character voices.
- ZipVoice remains available in dev installs (legacy), but Pocket TTS is
  the recommended cloning engine going forward; the packaged build works
  with Pocket once its venv is installed on the target machine.
- **Update (same day): ONNX path preferred.** The KevinAHM/pocket-tts-onnx
  INT8 bundle (CC-BY-4.0, public, ~165 MB) runs in the **main venv** via
  onnxruntime — no venv, no torch upgrade, no HF token for bundled voices.
  Measured here: load 1.1 s, warm synth ~0.45× realtime on CPU, cloning
  from WAV works. `_speak_pocket` now prefers the ONNX bundle
  (`models/pocket_onnx/`, downloadable from the Pocket tab) and falls back
  to the torch worker. This also removes the gated-download friction for
  end users entirely.
