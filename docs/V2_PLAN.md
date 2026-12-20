# VibeType V2 Plan — Plugin Engines + Modern GUI

Status: **proposal** (2026-12-20). V1 is still a beta; this document is the
research + architecture plan for a plugin-based V2 with a modern, marketable
GUI. Nothing here is implemented yet — decision gates are marked §7.

## TL;DR recommendation

**Tauri 2 shell + web frontend (Svelte or React) + the existing Python
backend as a sidecar**, talking over an expanded localhost HTTP API.
Engines become **manifest-driven plugins** (builtin, user-installed, or
bring-your-own-model) registered in a central engine registry. Themes are
design-token JSON driving CSS variables. The Python engine code, whisper.cpp,
speech.cpp, and ONNX models all carry over unchanged — only the GUI layer
and the engine-selection plumbing are new.

## 0. Desktop-first principle (non-negotiable)

VibeType is a **desktop app**, not a browser app: its core value is working
*anywhere on the PC* — global hotkeys, dictating into any application via
text injection, reading the current selection/clipboard in any app, and
(looking ahead) reading text anywhere on screen. The V2 GUI is only a
shell/settings surface; every OS-level capability lives in the native host
(Tauri/Rust plugins for shortcuts/tray/clipboard) and the Python sidecar
(hotkey listener, capture, injection, engines). A future `screen` engine
kind (capture + OCR/vision adapters) fits the same plugin system — see §4.2.

---

## 1. Where V1 stands (exit criteria for 1.0)

V1 (current) is feature-complete but beta-grade: see `docs/APP_AUDIT.md` §1b
for the per-finding status (32 Fixed / 15 Partial / 1 Open after 2026-12-20).
Release-1.0 blockers worth closing first:

- Working tree committed (35+ dirty entries today) with a version tag
- Intermittent Kokoro native crash (§15 of know_fixed_bugs) reproduced or
  accepted-risk documented
- Real-recording Parakeet vs Whisper A/B on the user's webcam mic decided
  (default engine choice)
- ZipVoice-in-packaged-build story decided (external venv vs engine pack)

## 2. V2 goals / non-goals

Goals:

- **Plugin engines:** users can add/select STT, TTS, and enhancement engines,
  and bring their own models, without recompiling the app.
- **Sexy GUI:** a modern, themeable, web-grade interface that looks like a
  product (the "Electron look") without Electron's weight.
- **Lightweight:** small shell; heavy models downloaded on demand, not bundled.
- **Marketable:** clean installer, code signing, auto-update, sane licensing.

Non-goals:

- Rewriting working engine code (whisper.cpp, speech.cpp, Kokoro/Piper ONNX
  runners all stay).
- Cloud accounts/sync (local-first stays the identity).
- Mobile.

## 3. GUI framework options (researched 2026-12-20)

| Option | Look | Shell size | Python backend | Effort | License note |
|---|---|---|---|---|---|
| **Tauri 2 + web frontend** | ★★★★★ any web design | ~1–10 MB (+ models on demand) | Sidecar (frozen Python via PyInstaller) or localhost HTTP | Medium (new frontend; backend mostly reused) | MIT/Apache — clean for commercial |
| Electron + React | ★★★★★ | 100 MB+ (bundled Chromium) | Sidecar/HTTP same as Tauri | Medium | MIT |
| PySide6 + QFluentWidgets | ★★★★★ Win11 Fluent | ~30–80 MB with PySide6 | Native (all-Python rewrite of GUI layer) | Medium–high | **GPLv3 / paid commercial license** — a real constraint if selling |
| CustomTkinter | ★★★☆ rounded modern tk | ~2 MB (pure Python) | Native | Low–medium (incremental from current ttk) | MIT |
| Flet (Flutter) | ★★★★ Material | ~10–30 MB | Native Python UI code | Medium (rewrite UI in Flet) | MIT/Apache |
| Go + Fyne/Wails | ★★★ native-ish | ~10 MB single binary | Sidecar/HTTP (Go host) | High (new host language) | BSD/MIT |
| Avalonia (.NET) | ★★★★ Fluent-ish | ~30 MB | Sidecar/HTTP | High (C# host) | MIT |

Key facts grounding this:

- **Tauri** uses the system's WebView2 (Windows 11 ships it), so the shell
  binary is tiny (minimal apps < 600 KB before sidecars/models), the Rust
  host is memory-safe and security-audited, and *any* HTML/CSS/JS frontend
  works. Tauri also has a first-class **sidecar** mechanism for spawning a
  bundled external binary — exactly our frozen-Python backend shape.
- **Electron** gives the same web UI freedom but ships a whole Chromium per
  app (100 MB+), which fights the "lightweight" goal when the Python
  backend + models already dominate size.
- **PyQt-Fluent-Widgets** is the prettiest Python-native option but is
  GPLv3 for non-commercial use with a paid commercial license — fine for a
  free beta, a problem for a paid product.
- **CustomTkinter** is the incremental path: it can restyle the *existing*
  app tab-by-tab, but the ceiling is "nicer tkinter," not web-grade design.

**Recommendation: Tauri 2 + Svelte (or React) frontend, Python backend as a
sidecar speaking expanded localhost HTTP + SSE.** The current REST API
(9031) already proves the frontend/backend split works; V2 grows it into
the full control plane (settings, devices, engines, status events, audio
levels). The Rust host owns windows/tray/updater; Python owns engines.

Fallback if Tauri feels too new: ship the CustomTkinter reskin of V1 as
"V1.5" while V2 is built — the engine-plugin backend (below) is identical
either way, which is the point: **do the plugin backend first, GUI second.**

## 4. Engine plugin architecture

### 4.1 Adapter interface (Python, in the backend)

One small protocol per engine kind, implemented by thin adapters around
today's functions:

```python
class STTEngine(Protocol):
    id: str
    def load(self) -> None: ...
    def transcribe(self, wav_path: str, language: str | None) -> str: ...
    def health(self) -> dict: ...          # available? model present? detail

class TTSEngine(Protocol):
    id: str
    def load(self) -> None: ...
    def voices(self, language: str | None) -> list[str]: ...
    def synthesize(self, text, voice, language, speed) -> AudioChunk*  # streaming or whole
    def health(self) -> dict: ...

class EnhanceEngine(Protocol):
    id: str
    def enhance(self, wav_path: str) -> str: ...  # returns (possibly new) path
```

Device routing, queueing, interruption, symbol mapping, and timeouts stay
in the host (today's `core/tts.py` worker becomes the TTS-plugin host).

### 4.2 Manifests and discovery

Each engine is a folder with an `engine.toml`:

```toml
id = "parakeet-tdt"
name = "Parakeet TDT 0.6B v3"
kind = "stt"                      # stt | tts | enhance
version = "1.0.0"
entry = { type = "subprocess", command = "speech asr {model} {audio}" }
capabilities = ["streaming=false", "languages=auto", "punctuation=true"]
models = [
  { file = "parakeet-tdt-0.6B-v3-Q8_0.gguf", url = "https://…", sha256 = "…", size = 668107680 },
]
settings = "../../schemas/parakeet.settings.json"   # JSON Schema → generated UI
permissions = ["execute:bin/speech_cpp", "read:models/asr"]
license = "CC-BY-4.0 (weights)"
```

Discovery order: `engines/builtin/` (shipped manifests wrapping current
engines) → user engines `~/.VibeType/engines/` (drag-in folders or zips) →
community registry (static JSON index of manifest URLs, fetched on demand).

Entry types:

1. **subprocess** — command template + `{model}`/`{audio}`/`{text}` placeholders
   (whisper.cpp, speech.cpp, Piper CLI, system `say`/`espeak-ng`, …)
2. **onnx** — backend-hosted onnxruntime runner configs (Kokoro/Piper-style)
3. **python** — in-process adapter module (trusted, local installs only)
4. **http** — OpenAI-compatible endpoints (bring-your-own-key/cloud engines)

### 4.3 Bring-your-own-model wizards

Templates for the common cases, generated from the manifest schema:

- "Whisper GGUF" — pick a `.bin` + language lines → whisper.cpp subprocess adapter
- "Parakeet GGUF" — pick a speech.cpp-layout GGUF → speech asr adapter
- "ONNX TTS" — pick model+voices+config JSON → host onnxruntime runner
- "HTTP engine" — base URL + API key + model name → OpenAI-compatible adapter

Model downloads go through a **model manager** (progress, SHA-256 verify,
resume — speech.cpp's `pull` already behaves this way and is the pattern to
copy). This also solves V1's ZipVoice problem: ZipVoice becomes a
downloadable *engine pack* with its own managed venv, installed on demand
instead of bundled.

### 4.4 Settings UI generated from schemas

Engine settings are declared as JSON Schema in the manifest; both the
current Settings window (later) and the V2 web GUI (from day one) render
forms from the schema — new engines appear in UI with zero app code changes.

## 5. Theme system

- **Design tokens** (`theme.json`): colors (bg/surface/accent/text/border),
  radius, spacing, font stack. Web frontend maps tokens → CSS variables;
  tray/status overlay read the same tokens (tray icon tint variants).
- **Builtins:** Midnight (current dark), Paper (light), and user themes in
  `~/.VibeType/themes/` (drag-in JSON). Accent-color picker + density
  (comfortable/compact) as first-class settings.
- Dark/light follows the OS by default (tokens ship both schemes).

## 6. Backend evolution (mostly reuse)

1. Extract `core/engines/` adapters from `core/tts.py` / `core/transcription.py`
   / `core/audio_enhance.py` behind the §4.1 protocols (behavior-preserving).
2. Grow the REST API to a v2 control plane: settings CRUD (JSON merge),
   device enumeration, engine registry/models, dictation records,
   **SSE event stream** for status + level meter + live transcript
   (replaces Tk polling). Keep the v1 Kokoro endpoints for compatibility.
   Token auth already exists; LAN bind stays opt-in.
3. Config stays JSON (`~/.VibeType/config.json`, DPAPI secrets) — no SQLite
   needed; an optional SQLite history store can come later purely for
   transcript search/analytics if wanted.
4. Keep Job-Object child management and the frozen sidecar entry flags —
   they become the Tauri sidecar contract unchanged.

## 7. Roadmap & decision gates

| Phase | Scope | Gate |
|---|---|---|
| V1.0 | Close audit partials, commit + tag, decide default STT engine from real-recording A/B | User sign-off |
| V2.0 MVP | Tauri shell + web settings parity + dictation flow + builtin engines (whisper/parakeet/kokoro/piper/sapi/openai/re-use) + model manager | **Decide frontend stack (Svelte vs React) and sidecar packaging** |
| V2.1 | Plugin SDK: manifests, BYO-model wizards, user engine folders, schema-generated settings | Security review of `python`/`http` entry types |
| V2.2 | Theme editor + community registry index; ZipVoice as downloadable engine pack; auto-update | — |
| V2.3 (optional) | Rust host absorbs hotkey/audio capture for latency; Python engines become pure workers | Only if profiling demands it |

Risks: Tauri sidecar startup cost (frozen Python is slow to boot — mitigate
with a splash/loading state and lazy engine loads); WebView2 absence on old
Windows 10 (fallback: bundle WebView2 bootstrapper in the installer);
plugin trust model (subprocess/http entries are powerful — manifests must
declare permissions and the UI must show them before enabling an engine).

## 8. Decision needed from you

1. **Frontend stack:** Tauri + Svelte (recommended) vs Tauri + React vs
   CustomTkinter reskin of V1 as an interim 1.5?
2. **Default STT engine for 1.0:** Parakeet (eval winner) or Whisper-small
   (incumbent with VAD options)?
3. **Monetization intent:** free/open-source vs paid — decides widget-library
   licensing (rules PyQt-Fluent-Widgets in or out) and update-channel design.
