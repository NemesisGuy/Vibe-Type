# Changelog

All notable changes to this project are documented here.

## 2026-12-20 — Modern GUI (sv_ttk) + audit completion sweep

Summary:
- **Modern Settings look:** switched from legacy vista/manual palette to the sv_ttk Sun-Valley theme (dark/light, "System" follows the Windows app theme via registry), with explicit surface colors for frames/notebook/checkbuttons and themed Text/Listbox widgets. Screenshot-verified. Root tray theme aligned to the same logic. (CustomTkinter/PySide6-Fluent rewrites remain optional future work — see audit §1b.)
- **Audit status table** added (`docs/APP_AUDIT.md` §1b): every finding A1–C12 marked Fixed/Partial/Open with notes.
- **Smaller completions:** SAPI Enabled checkbox + save wiring; OpenAI model name now read from config; clipboard-privacy label made honest; dead duplicate `AppState` class removed; transcription provider case-normalized; MCP subprocess UTF-8 decoding; API docs now state the loopback default + optional token auth.
- **About section:** version (`core/version.py`, currently `1.0.0-beta`), Python/platform, config/log paths and repo links in a new Settings → About tab, plus a tray **About** menu item and left-click tray icon opens Settings. Tray also gained **Toggle Dictation**.
- **Audit completion:** default-device marking in dropdowns, config deep-merge type guards, API rate limiting (429), microsecond transcript filenames, pytest green (104 tests) + GitHub Actions workflow.
- **Tests:** 104 passing (pytest) / 101 (unittest).

## 2026-12-20 — Settings test-button device routing fix

- Piper test and normal Piper speech now honor the selected output device (`PiperTTS.stream(device_index=...)` plumbed through `_speak_piper`/`test_piper_voice`); previously Piper played to the Windows default device and appeared silent on the selected speaker.
- OpenAI test/speak paths: 30 s client timeout, WAV response played via sounddevice on the selected device.
- Settings test buttons now warn in-UI (no SAPI voice selected / no OpenAI key) instead of failing silently to the log; notes added that SAPI uses the Windows default output and ZipVoice's first test may take minutes (subprocess cold load). Cleared a persisted placeholder Piper voice (`"N/A (single voice model)"`) from live config. See `know_fixed_bugs_to_avoid.md` §16. Tests: 73 passing (new device-routing suite).

## 2026-12-20 — Remaining audit items: meter extraction, save-merge, spec trim

Summary:
- **Settings extraction:** mic level meter moved to `gui/mic_level.py` (`MicLevelMeter`); Settings save now reload-merges onto the current config file (tray changes made while Settings is open are no longer clobbered); numeric entries (API port, transcript limit, MCP port) parse-guarded instead of crashing Save.
- **Prompt/theme unification:** dead `prompt_templates` defaults removed, legacy tray mode names (`Assistant`/`Corrector`/`Summarizer`) migrated to real prompt keys on load, `active_prompt` default aligned to `Chat`; theme manager "System" now matches Settings (native vista on Windows).
- **First-run welcome** dialog opening Settings on the Audio I/O tab.
- **Bounded TTS queue** (drop-oldest at 100), API port pre-flight check, UTF-8 subprocess decoding in enhancement.
- **Spec trim:** packaged build now bundles only the configured/default Piper voices and a keep-set of Whisper models (tiny/base/small/medium + Silero), cutting dist size by several GB.
- **Tests:** 71 passing (added output-device resolution + VAD forwarding coverage; fixed test isolation bug where the suite flipped live `mcp.auto_start`).
- Real-clip spot check added to `docs/PARAKEET_EVAL.md`: Parakeet transcribed the user's enhanced webcam clip intelligibly where Whisper-small hallucinated.

## 2026-12-20 — PyInstaller build verified working

- `pyinstaller VibeType.spec` builds `dist/VibeType/VibeType.exe`; smoke-launched successfully: tray main process plus frozen `--vibetype-api` (127.0.0.1:9031, `/status` OK) and `--vibetype-mcp` (127.0.0.1:9032, `/health` OK) children.
- Frozen child dispatch moved to the top of `VibeType.py` (before heavy imports); spec now bundles package data for `kokoro_onnx`, `misaki`, `language_tags`, and `espeakng_loader` (each missing piece found via frozen tracebacks), plus `models/asr`.
- Final trimmed rebuild verified 2026-12-20: dist is 7.76 GB (Piper keep-set incl. `vasco`, Whisper keep-set tiny/base/small/medium + Silero), packaged exe smoke-launched with tray + API (9031) + MCP (9032) all healthy on loopback. ZipVoice still requires the external `.venv_zipvoice`.

## 2026-12-20 — Parakeet STT engine, DPAPI keys, lazy Kokoro tab, onboarding

Summary:
- **Parakeet evaluated and integrated:** speech.cpp Parakeet TDT 0.6B v3 Q8_0 won the noisy-clip eval (12.6% vs 18.9% mean WER, ~0.9 s vs ~8.9 s per clip vs whisper-small; RE-USE enhancement hurt/helped neither on synthetic noise). Added as opt-in `audio.stt_engine` (Settings → Hardware), Whisper fallback intact. Full results in `docs/PARAKEET_EVAL.md`.
- **Whisper VAD threshold + temperature-inc knobs** in Settings (Hardware tab), forwarded to whisper-cli (`-vt`, `-tpi`).
- **DPAPI key storage:** Fernet key now wrapped with Windows DPAPI (`vibetype.key.dpapi`); legacy plaintext key migrated automatically on first load.
- **Lazy Kokoro tab:** model/language/voice lists now populate on first visit to the Kokoro tab instead of initializing the ONNX engine during Settings construction.
- **First-run welcome:** on very first launch the app offers to open Settings (mic/speaker setup) instead of silently hiding in the tray.
- **Tests:** 71 passing (added Parakeet/VAD-forwarding coverage).

## 2026-12-20 — VAD, device-by-name, Job Object, more tests

Summary:
- **Whisper VAD toggle:** Silero VAD via whisper-cli's built-in `--vad` (`models/whisper/ggml-silero-v5.1.2.bin`, MIT, 885 KB — chosen over WebRTC VAD whose pip package is sdist-only here and needs an MSVC build). Controlled by `audio.whisper_vad` (default off) with a Hardware-tab checkbox; missing model falls back to plain transcription with a warning.
- **Devices by name:** output device now also persisted/resolved by name + host API (like the microphone), preselects the system-default output when the saved one is gone, and both device dropdowns gained Refresh buttons.
- **MCP host/port fields** in Settings (MCP tab), saved to `mcp.host`/`mcp.port`.
- **Job Object kill-on-close:** API/MCP children are assigned to a Windows Job Object (`core/process_job.py`) so they cannot orphan even when the app is hard-killed or crashes — verified experimentally.
- **Tests:** 68 passing (added VAD forwarding + output-device resolution suites).

Key changes:
- `core/transcription.py`: `--vad -vm <silero model>` when enabled and present.
- `core/tts.py`: `get_output_device_details()`, `get_default_output_device_index()`, `resolve_output_device_index()`; worker resolves by name.
- `gui/settings_window.py`: VAD checkbox, device Refresh buttons, MCP host/port entries, output save-by-name.
- `core/process_job.py` (new), wired into `core/api_manager.py` and `MCP/manager.py` spawns.
- `docs/APP_AUDIT.md`: Phase 2/3 items updated.

## 2026-12-20 — Audit Phases 1–3 (correctness, audio quality, tests)

Summary:
- **Sessions can't corrupt each other:** recordings are per-session files (`recording_<ts>_<uuid>.wav`) with per-session stop events; capture failure no longer re-transcribes the previous clip; processing is serialized under a lock and deletes session audio afterwards.
- **Typed transcription errors:** `TranscriptionError` replaces error strings (real transcripts containing "error" are no longer discarded); whisper subprocess has a 180 s timeout; language/beam/threads are configurable and forwarded. Status always returns to Idle.
- **Config safety:** atomic save (temp + replace + fsync); `load_config()` no longer spins up PyAudio on every call (lazy, cached default-device probe).
- **Privacy toggles enforced:** microphone gate in dictation, hotkey gate in the listener, local-only mode blocks non-local Ollama endpoints.
- **Settings:** Whisper model dropdown (from actual `ggml-*.bin` files) + language dropdown, API host/token fields, placeholder-clobber guards (Ollama/Kokoro/Piper/output), mic persisted by name+host API, save dialog offers Restart with accurate guidance, construction-failure cleanup in the tray opener.
- **API/MCP hardening:** single API lifecycle owner (Settings Stop now stops the real server); default bind loopback `127.0.0.1` (live config migrated) with optional `X-API-Key` token and input limits; MCP loopback transport security + `VIBETYPE_MCP_*` env contract.
- **Tray:** AI Mode now writes the real `active_prompt` key (Chat/Explain/Summarize/Correct); Toggle Dictation item; `atexit` child cleanup.
- **Audio quality:** enhance step now anti-aliases resampling, trims silence, and gain-normalizes toward −20 dBFS RMS.
- **Crash diagnostics:** `faulthandler` enabled at startup (see known-bugs §15 for the intermittent Kokoro read-aloud crash investigation).
- **Requirements/spec:** one canonical UTF-8 `requirements.txt` (+ `requirements-zipvoice.txt`); old files removed. `VibeType.spec` rewritten (one-folder, correct data trees) and tracked.
- **Tests:** 61 unittest tests, all passing — new suites for the symbol mapper, transcription, audio enhance, hotkey handler, config manager, and audio capture devices; fixed `test_prompts` and made perf-monitor tests discoverable.

Key changes:
- `core/audio_capture.py`: per-session files/events, capture success propagation, `get_input_device_details()` + `resolve_input_device_index()`, overflow-safe reads, logger.
- `core/transcription.py`: `TranscriptionError`, timeout, language/beam/thread forwarding, UTF-8 subprocess decoding, logger.
- `core/app_state.py`: processing lock, try/finally with session cleanup, mic privacy gate, daemon processing thread.
- `core/config_manager.py`: atomic save, lazy cached default device, API defaults (loopback + token in encryption allowlist).
- `core/api_manager.py`: rewritten as single subprocess lifecycle owner (tree-kill stop).
- `api/api.py`: token auth hook, text/speed validation + caps, loopback default bind.
- `MCP/manager.py`, `MCP/vibetts_mcp_server.py`: MCP env contract, loopback transport security.
- `gui/settings_window.py`, `gui/tray_app.py`: see summary above.
- `core/audio_enhance.py`: anti-alias resample, trim + gain normalization.
- `VibeType.py`: delegates API auto-start to api_manager; faulthandler.
- `tests/`: six new test files + two fixed.
- Docs: audit status updated (`docs/APP_AUDIT.md`), crash documented (`know_fixed_bugs_to_avoid.md` §15).

## 2026-12-20 — Audit Phase 0 Quick Wins

Summary:
- **Dead hotkeys bound:** `summarize_text`, `correct_text`, `interrupt_speech` now registered, and `speak_from_clipboard` key fixed (old `speak_clipboard` kept as alias) — see audit finding B13 in `docs/APP_AUDIT.md`.
- **Settings Cancel cleanup fixed:** Cancel now runs `_cleanup_and_destroy` (stops mic level thread, clears MCP log callback); previously it bypassed cleanup, leaving the microphone streaming after the dialog closed.
- **Output-device save guard:** a valid saved speaker is no longer clobbered with `null`/`-1` when nothing valid is selected (mirrors the existing mic guard).
- **Logging wired:** `VibeType.main()` now calls `configure_logging()` — rotating log active at `~/.VibeType/logs/vibetype.log`.
- **Tray:** added **Stop Speaking** item; Help now links to this repo (`NemesisGuy/Vibe-Type`); `tray_icon` initialized to `None` to close a startup race.
- **Repo hygiene:** `.venv_zipvoice/` and `tmp_*` gitignored; tracked `tmp_ollama_*` files untracked; dead `gui/main_window.py` moved to `dev/main_window_dead.py`, empty `gui/tray_icon.py` deleted, stale settings-window snapshots removed.

Key changes:
- `core/hotkey_handler.py`: imports + action map for summarize/correct/interrupt/speak-from-clipboard.
- `gui/settings_window.py`: Cancel deferred destroy lookup; output-device save guard.
- `gui/tray_app.py`: `tray_icon = None` init, Help URL, Stop Speaking menu item.
- `VibeType.py`: `configure_logging()` call in `main()`.
- `docs/APP_AUDIT.md`: Phase 0 marked implemented with verification notes.

## 2026-12-20 — Audio I/O, STT and Speech Fixes

Summary:
- **Microphone selection restored:** The Audio I/O tab gained a Microphone (Input) dropdown (plus Test Mic), persisted to the top-level `input_device_index` that recording actually reads, with a fallback to the system default when the saved index is stale.
- **Live mic level meter:** Added an on/off "Show live level" toggle with a smoothed RMS/Peak dBFS bar in the Audio I/O tab, streaming from the selected mic without recording anything.
- **WASAPI native-rate fallback:** Input streams now retry at the device's native sample rate when 16 kHz is rejected (`Errno -9997`), fixing WASAPI-only mics in the test, meter, and dictation recording.
- **Dictation transcription fixed (two bugs):** Whisper model path corrected to `models/whisper/ggml-{model}.bin`, and the invalid `--gpu` flag removed (this whisper-cli build is GPU by default; CPU now passes `--no-gpu`). Dictation is a single Alt+CapsLock toggle: press to record, press again to stop, transcribe, and inject at the cursor.
- **cp1252 console crash fixed:** stdout/stderr are reconfigured to UTF-8 at startup so logging user text containing characters like `→` can no longer throw `UnicodeEncodeError`.
- **Symbol-to-words speech mapper:** `speak_text()` now maps symbols/digraphs (`→`, `★`, `√`, `<=`, `\`, `_`, ...) to spoken words and normalizes curly punctuation before TTS, while preserving letters in any script for the multilingual engines.

Key changes:
- `core/audio_capture.py`: `get_input_devices()`, `test_input_device()`, `iter_input_levels()`, and `_open_input_stream()` native-rate fallback, shared by test/meter/recording.
- `gui/settings_window.py`: Microphone (Input) frame with device dropdown, Test Mic, and the live level meter (worker thread → queue → 50 ms Tk poll, stops on toggle-off/device change/window close).
- `core/transcription.py`: Model path now `models/whisper/...`; execution-provider flag logic corrected for this whisper-cli build.
- `VibeType.py`: UTF-8 stdio reconfiguration at the start of `main()`.
- `core/tts.py`: `map_symbols_for_speech()` applied in `speak_text()`.
- `docs/know_fixed_bugs_to_avoid.md`: Entries 8–14 document root causes and lessons for all of the above.

## 2025-10-27 — Realtime Voice Chat Removal

Summary:
- **Removed unstable realtime stack:** Deleted the experimental realtime chat subsystem, including STT backends, VAD helpers, and session management hooks.
- **Lean configuration defaults:** Dropped the `realtime_chat` block from `config_manager` and updated documentation to note the removal.
- **UI cleanup:** Restored settings UI to pre-realtime state and removed references to latency telemetry and conversation logs.

Key changes:
- `core/app_state.py`: Removed realtime session helpers, latency tracking, and transcript preview callbacks.
- `core/config_manager.py`: Eliminated realtime defaults so new configs no longer seed unused keys.
- `docs/README.md`, `docs/API.md`, `docs/FEATURES.md`: Updated to reflect the removal and provide historical context only.
- `docs/realtime_voice_chat_plan.md`: Marked as archived for reference.

## 2025-10-23 — ZipVoice Virtual Environment Split

Summary:
- **Dedicated Runtime:** Added a standalone `.venv_zipvoice` environment so ZipVoice can run with `numpy<2` alongside the main app which remains on NumPy 2.x for Kokoro and Whisper.
- **Subprocess Execution:** The core TTS pipeline now spawns ZipVoice inside that venv, eliminating import-time dependency conflicts while keeping playback wiring unchanged for the user.
- **Regression Coverage:** Added unit tests around the subprocess payload builder and venv detection to guard against future regressions.
- **Logging Utilities:** Introduced `core.logging_utils.configure_logging()` plus README guidance so users can enable rotating file + console logging with one call.
- **Realtime Orchestrator:** Delivered `RealtimeConversationManager`, wiring transcript events to LLM responses and queueing assistant speech with state transitions for the upcoming voice chat loop.
- **LLM Streaming Adapter:** Created `OllamaStreamer` with byte-safe chunk parsing and unit coverage to back the upcoming streaming playback integration.
- **Streaming Conversation Loop:** `RealtimeConversationManager` now accepts streaming LLM adapters, token callbacks, and a sentence chunker so Step 5 can surface tokens mid-generation without breaking existing speech playback.
- **Realtime Chat Control UI:** Added a dedicated settings tab with session controls, device routing, backend selection, and live chat logs to manage the voice chat loop from the GUI.
- **Latency Telemetry:** Tracked LLM, TTS, and round-trip timings with a realtime metrics panel inside the Realtime Chat tab.
- **Overlay Sync:** Hooked realtime conversation states into the tray overlay so users see live Listening/Thinking/Speaking updates during sessions.

Key changes:
- `core/zipvoice_runner.py`: New helper responsible for locating the ZipVoice interpreter, building synthesis specs, and reading generated audio.
- `zipvoice_tts/subprocess_synth.py`: Minimal entrypoint run inside `.venv_zipvoice` to synthesise audio and emit a WAV file.
- `core/tts.py`: Updated ZipVoice integration to call the subprocess runner and handle playback/fallback logic.
- `tests/test_zipvoice_runner.py`: Verifies environment discovery, spec normalisation, and subprocess wiring via mocks.
- Documentation: README now includes an “Enabling Logging” snippet that highlights log rotation behaviour and default paths.
- `core/realtime/conversation.py` + `tests/test_realtime_conversation.py`: New async-friendly conversation loop with unit coverage for history trimming and end-to-end flow.
- `core/realtime/llm_streamer.py` + `tests/test_llm_streamer.py`: Streaming abstraction for Ollama responses with coverage for prompt construction, chunk parsing, and HTTP failure handling.
- `core/realtime/conversation.py`: Updated to integrate streaming generators, sentence chunking, and token callbacks while preserving the existing blocking LLM pathway.
- `gui/settings_window.py`: New 🗣️ Realtime Chat tab for starting/stopping sessions, selecting devices/models, and viewing chat logs.
- `core/performance_monitor.py`, `core/app_state.py`, `gui/settings_window.py`: Added realtime latency tracker, GUI telemetry display, and supporting helpers with unit coverage in `tests/test_performance_monitor.py` and `tests/test_realtime_conversation.py`.
- `core/app_state.py`, `core/realtime/conversation.py`, `tests/test_realtime_conversation.py`: Synced realtime state transitions to the status overlay with log breadcrumbs and unit assertions.

## 2025-10-17 — ZipVoice Voice Cloning Integration

Summary:
- **ZipVoice TTS Provider:** Added first-class support for the ZipVoice streaming pipeline, enabling quick voice cloning from prompt samples with native PyTorch GPU acceleration (with optional ONNX Runtime support).
- **Settings UI:** Introduced a dedicated **🧬 ZipVoice TTS** tab with controls to enable the provider, choose bundled samples, adjust speed, and trigger one-click tests.
- **Configuration Defaults:** Updated `config_manager` to seed new ZipVoice settings so the provider can be toggled without manual JSON edits.
- **Documentation & Tests:** Refreshed README/FEATURES docs to describe the new provider and added unit coverage (`tests/test_zipvoice_manager.py`) for prompt discovery helpers.

Key changes:
- `core/zipvoice_manager.py`: New helper module for sample discovery, prompt resolution, and folder shortcuts.
- `core/tts.py`: Integrated ZipVoice session management, playback logic with fallback audio buffering, and a test helper for the GUI.
- `gui/settings_window.py`: Added the ZipVoice tab, sample preview UI, active provider dropdown update, and save/test wiring.
- `tests/test_zipvoice_manager.py`: Validates bundled samples and prompt resolution behavior.
- Documentation updates in `README.md` and `docs/FEATURES.md` to highlight the voice cloning workflow.

## 2025-10-09 — MCP Server Fixes and GUI Testing

Summary:
- **Fixed Sequential Batch Speech**: The `/speak_batch` endpoint in `vibetts_mcp_server.py` now correctly iterates through all items and calls `core.tts.speak_text` for each one. The underlying TTS queue and playback lock in `core/tts.py` ensure these items are spoken sequentially, not in parallel, resolving the overlapping audio issue.
- **Fixed Phoneme Generation**: The `/phonemes` endpoint in `vibetts_mcp_server.py` now correctly uses the `kokoro_tts_instance.phonemize_text` method, which leverages the powerful polyglot chunker from `kokoro_tts.py`. This guarantees accurate and reliable phoneme generation for multiple languages.
- **Added GUI Test Utilities**: To facilitate easy testing, the MCP tab in the settings window now includes "Test /speak_batch" and "Test /phonemes" buttons. These allow for direct verification of the fixed endpoints from the GUI.
- **Consolidated Server Logic**: The MCP server logic has been successfully consolidated into `vibetts_mcp_server.py`, and the redundant `fastmcp.py` has been removed.

Key changes:
- `MCP/vibetts_mcp_server.py`: Updated `/speak_batch` and `/phonemes` handlers to call the correct, robust core logic in `core/tts.py`.
- `gui/settings_window.py`: Added new buttons and handler functions to test the MCP endpoints directly.
- `core/tts.py`: Verified that the existing `tts_playback_lock` correctly serializes all speech requests, solving the batch overlap problem.
- **Documentation**: Updated `CHANGELOG.md` and `know_fixed_bugs_to_avoid.md` to reflect these final fixes.

## 2025-10-08 — MCP server endpoints + GUI health/test controls

Summary:
- Added a lightweight MCP HTTP server with simple speech endpoints and live log streaming to the MCP tab.
- Implemented sequential queuing for local HTTP batch speech (no overlap).
- Enhanced GUI MCP tab with Ping /health, Test Speak, and Clear Logs.
- Persisted MCP auto-start in settings.

Key changes:
- MCP Server (local HTTP)
  - Endpoints:
    - GET /health -> "ok"
    - POST /speak { text } -> enqueues one utterance
    - POST /speak_batch { texts: [...] } -> enqueues all items sequentially
  - Line-buffered stdout for immediate UI logs.
  - Address reuse to reduce restart bind errors on Windows.
- GUI (Settings → 🛠️ MCP)
  - New buttons: Ping MCP /health, Test Speak (Hello), Clear Logs.
  - Start/Stop/Restart MCP controls remain; auto-start persisted.
- Manager
  - MCP subprocess started unbuffered (PYTHONUNBUFFERED=1) so logs stream to UI in real time.

Known issues:
- Phoneme tool: Returns `phonemes: null` with error `"NoneType" object is not iterable` for some texts. This is a server-side G2P handler behavior; recommend coercing None to [] before iterating.
- The external “MCP speak_batch tool” may start multiple items simultaneously. Use the local HTTP /speak_batch (now sequential) or update the tool wrapper to enqueue per line.

Recommendations / Next steps:
- Wire the MCP tool’s `speak_batch` to call the local HTTP `/speak_batch` for guaranteed sequential playback.
- Fix phoneme handler: always return a list (empty on failure) and include an error field.
- Optional: auto-refresh health indicator in MCP tab (periodic /health ping).
- Optional: add `/status` with queue size; add `/stop` and `/clear_queue` endpoints.

Docs:
- Added docs/MCP.md (endpoints, GUI controls, quick tests, troubleshooting, roadmap).
- README updated with "MCP Server & GUI" section.

## 2025-09-24 — API auto-start + MCP integration stabilization

Summary:
- Fixed API auto-start import issues and stabilized MCP-driven TTS.
- Converted Kokoro “speak” to return-fast with background playback, added queue/backpressure and a watchdog.
- Hardened MCP client with timeouts, connection handling, and batching.
- Added health/status endpoints and a friendly root index.

Breaking symptoms observed:
- API auto-start failed due to missing PYTHONPATH and wrong CWD.
- HTTP requests to /speak hung while TTS was playing.
- Occasional ReadTimeouts and lingering connections.
- Name collision with local `MCP/mcp.py` shadowing the `mcp` package.
- IDE MCP logs showed permission errors when writing to protected paths.

Key changes:
- API
  - Return-fast speak (200, `{ status: "in_progress" }`).
  - Background TTS playback with a single worker (ThreadPoolExecutor) and small queue (MAX_QUEUE=3).
  - Per-job watchdog (MAX_SPEAK_SECONDS=20) to interrupt stuck streams.
  - Add `Connection: close` on responses to avoid lingering sockets.
  - Add `/status` (root) and `/api/v1/status` for health + queue metrics.
  - Add root `/` JSON index with endpoint discovery.
  - Prefer Waitress WSGI; Flask dev server used with `threaded=True` fallback.
  - Read host/port from env `VIBETYPE_API_HOST`/`VIBETYPE_API_PORT`.
- MCP
  - Read API host/port from env; map `0.0.0.0` to `127.0.0.1` for clients.
  - Lower read timeout; treat read timeouts as accepted success.
  - Send `Connection: close`; handle `429` busy explicitly.
  - Added `speak_batch` to reduce repeated approvals.
  - Aligned MCP Manager to pass env and PYTHONPATH; stream logs back to UI.
- App launcher
  - API readiness check switched from `/status` to `languages` endpoint.
  - Stream child stdout/stderr; print “API server is up” when ready.

Docs updated:
- `docs/API.md` updated with versioned endpoints, speak behavior, and health.
- `agents.md` updated with speech usage guidelines and batching.
- `know_fixed_bugs_to_avoid.md` updated with pitfalls and fixes.

Upgrade notes:
- Install Waitress in your `.venv` for more stable HTTP on Windows: `pip install waitress`.
- Ensure `MCP/mcp.py` is not shadowing the `mcp` package; use `vibetts_mcp_server.py`.
- Use `/status` or `/api/v1/status` to check queue metrics.
