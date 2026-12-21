# VibeType Application Audit — 2026-12-20

Point-in-time audit of where the app currently stands: what works, what is
broken or risky, what is missing, and a prioritized improvement roadmap.

- **Method:** four parallel static-audit passes (GUI/UI, core voice pipeline,
  API/MCP/security, tests/docs/packaging) with file:line evidence, followed by
  independent spot-checks of the highest-impact claims. No runtime pentesting.
- **Environment audited:** Windows, Python 3.11.9 (`.venv`), GTX 1080 Ti,
  Ryzen 5 3600. Live config at audit time: `whisper_model: small`,
  `audio.enhance_enabled: true`, `input_device_index: 41` (WASAPI camera mic),
  API auto-start on `0.0.0.0:9031`, MCP on `127.0.0.1:9032`.
- **Related docs:** [know_fixed_bugs_to_avoid.md](know_fixed_bugs_to_avoid.md)
  (entries 8–14 cover everything fixed on 2026-12-20) ·
  [CHANGELOG.md](CHANGELOG.md) · [FEATURES.md](FEATURES.md)

---

## 1. Executive summary

VibeType is a feature-rich, working local-first voice app: tray dictation with
text injection, AI modes via Ollama, five TTS engines (SAPI/OpenAI/Kokoro/
Piper/ZipVoice), a REST API, and an MCP server. The core loop
(record → RE-USE enhancement → whisper.cpp → inject) works end-to-end today.

The recurring theme of every serious finding is **drift between layers**:
the backend supports things the UI never exposes (Whisper model, language,
API host), the UI exposes things the backend never reads (privacy toggles,
tray AI Mode, API "Enable"), docs promise hotkeys that are not wired, and
the test/packaging/requirements layer has fallen behind the code. Nothing
here requires a rewrite — the fixes are mostly small and mechanical — but
16 High-severity items should be closed before calling the app stable.

| Severity | Count | IDs |
|---|---|---|
| High | 16 | A1–A16 |
| Medium | 20 | B1–B20 |
| Low | 12 groups | C1–C12 |

## 1b. Finding status (updated 2026-12-20, end of day)

| ID | Status | Note |
|---|---|---|
| A1 | Fixed | Loopback default bind + optional token + input caps (auth is opt-in) |
| A2 | Fixed | Single API lifecycle owner (`core/api_manager.py`) |
| A3 | Fixed | Per-session recording files + processing lock |
| A4 | Fixed | Capture success/failure propagates; no stale-file reuse |
| A5 | Fixed | Typed `TranscriptionError` (no substring gate) |
| A6 | Fixed | Mic/hotkey/local-only toggles enforced (clipboard caveat in C1) |
| A7 | Fixed | Atomic config save (temp + replace + fsync) |
| A8 | Fixed | All heavy tab data lazy (Kokoro/Piper/SAPI/Audio devices/Ollama fetch on first visit); construction-failure guard in tray opener |
| A9 | Fixed | Cancel runs cleanup (verified by GUI smoke) |
| A10 | Fixed | Placeholder-clobber guards on all dropdown saves |
| A11 | Fixed | Whisper model + language dropdowns wired |
| A12 | Fixed | Tray AI Mode writes real `active_prompt` keys |
| A13 | Fixed | `configure_logging()` wired; pipeline prints migrated to logger |
| A14 | Fixed | One canonical UTF-8 requirements (+ zipvoice freeze) |
| A15 | Fixed | Spec fixed/tracked; build + packaged smoke verified (ZipVoice external) |
| A16 | Fixed | 104 tests passing under both unittest and pytest; GitHub Actions workflow added (windows-latest) |
| B1 | Fixed | Subprocess timeouts (whisper 180 s, enhance 300 s) |
| B2 | Fixed | Silero VAD toggle + threshold, beam/threads/temp-inc config |
| B3 | Fixed | Processing try/finally always returns status to Idle |
| B4 | Fixed | Per-session stop events, overflow-safe reads, 5 s join |
| B5 | Fixed | Silence trim + gain normalization in enhance step |
| B6 | Fixed | Devices by name+hostAPI for mic and output, Refresh buttons, "(default)" marking in both dropdowns |
| B7 | Fixed | Lazy + cached default-device probe |
| B8 | Fixed | Atomic/lazy done; deep-merge type mismatches now skipped with warning instead of crashing load |
| B9 | Fixed | DPAPI-wrapped key (plaintext fallback only on DPAPI failure) |
| B10 | Fixed | MCP transport security + `VIBETYPE_MCP_*` env contract |
| B11 | Fixed | Text/queue caps + per-IP rate limiting (429) on the REST API; bounded TTS queue |
| B12 | Fixed | Job Object kill-on-close verified in real app + atexit cleanup |
| B13 | Fixed | All default hotkeys bound (+ alias) |
| B14 | Fixed | Reload-merge on save; numeric-entry crash guards |
| B15 | Fixed | Accurate restart messaging + Restart button in save dialog |
| B16 | Fixed | Stop Speaking, Toggle Dictation, About (version), left-click Settings, mic/speaker tray submenus, live server-status item, log/config folder shortcuts in About tab |
| B17 | Partial | Dead files removed/moved; meter, linked-entry helper, and API/MCP/Hardware tabs extracted to `gui/mic_level.py`, `gui/settings_helpers.py`, `gui/settings_tabs.py`; remaining tabs (General/Hotkeys/AI/TTS/Audio/Models) still in the main function |
| B18 | Fixed | Enhance failures surface via tray status text + Settings unavailable label (binaries now bundled) |
| B19 | Fixed | Session temps cleaned; transcript filenames now microsecond-resolution |
| B20 | Fixed | Hygiene fixed and committed (twice); tree clean and pushed |
| C1 | Fixed | Label honest; clipboard-privacy now types via keystrokes instead of touching the clipboard |
| C2 | Fixed | Cohere wired (backend + UI, local-only blocked); SAPI Enabled checkbox; OpenAI model from config; ZipVoice advanced keys remain JSON-only by design |
| C3 | Fixed | `tray_icon` initialized |
| C4 | Fixed | Provider string case-normalized |
| C5 | Fixed | Anti-alias prefilter on resample |
| C6 | Fixed | Ports unified on 9031; MCP test buttons read live host/port fields |
| C7 | Fixed | README Setup now documents every model's source/destination, V1_RELEASE_PLAN covers licensing + release checklist, API port/auth documented |
| C8 | Fixed | API error details scrubbed from responses (server logs keep full detail); loopback bind |
| C9 | Open | MCP stdio/HTTP duplication remains (documented) |
| C10 | Fixed | sv_ttk unified (Settings + root), System follows Windows light/dark |
| C11 | Fixed | UTF-8 decoding on subprocess pipes (transcription/enhance/MCP) |
| C12 | Fixed | uvicorn/starlette pinned directly; vendored `shell=True` untouched |

**GUI modernization (2026-12-20):** Settings now uses the sv_ttk Sun-Valley
theme (dark/light following config + Windows system theme for "System"),
with explicit surface colors for frames/notebook/checkbuttons and themed
plain-tk Text/Listbox widgets. Screenshot-verified. A full CustomTkinter or
PySide6-Fluent rewrite remains possible later if a deeper redesign is
wanted; sv_ttk was chosen as the lowest-risk modern look inside the current
tkinter architecture.

## 2. Current-state snapshot

| Component | File | Size | State |
|---|---|---|---|
| Entry point | `VibeType.py` | 127 lines | Tray-only; auto-starts API subprocess, MCP via import side-effect |
| Settings UI | `gui/settings_window.py` | 1,429 lines, 15 tabs | Live monolith; eagerly builds all tabs |
| Tray app | `gui/tray_app.py` | 241 lines | Live; Restart + clean Exit added 2026-12-20 |
| Pipeline state | `core/app_state.py` | 430 lines | Hotkey tasks, processing thread, MCP wrappers |
| TTS | `core/tts.py` | 703 lines | 5 engines, queue worker, symbol mapper |
| Config | `core/config_manager.py` | 189 lines | JSON at `~/.VibeType/config.json`, Fernet for 3 fields |
| Transcription | `core/transcription.py` | 98 lines | whisper.cpp subprocess; model path/`--gpu` fixed 2026-12-20 |
| Capture | `core/audio_capture.py` | 180 lines | PyAudio; WASAPI fallback + level meter added 2026-12-20 |
| Enhancement | `core/audio_enhance.py` | 110 lines | speech.cpp RE-USE subprocess; added 2026-12-20 |
| REST API | `api/api.py` | 314 lines | Flask/waitress, `0.0.0.0:9031`, no auth |
| MCP server | `MCP/vibetts_mcp_server.py` | 272 lines | FastMCP HTTP `127.0.0.1:9032` + stdio twin |

Other facts: 6 test files / 15 test functions; git working tree has
**21 modified + 14 untracked** entries (including load-bearing new source:
`core/audio_enhance.py`, `core/logging_utils.py`, `core/zipvoice_runner.py`);
runtime models/binaries are correctly gitignored (~6.8 GB in `models/`,
`bin/whisper_new/`, `bin/speech_cpp/`) but there is no documented way for a
fresh clone to obtain them.

## 3. What works well (keep)

- End-to-end dictation works, including on a noisy far-field webcam mic with
  enhancement on + `small` Whisper model (measured 2026-12-20).
- RE-USE enhancement at 16 kHz runs at ~3.3× real-time on the GTX 1080 Ti via
  speech.cpp Vulkan; WASAPI native-rate fallback makes all host-API device
  variants usable.
- Tray Restart/Exit now tree-kill API/MCP children (no more orphaned ports).
- Correct patterns already exist to copy: mic test and level meter use
  worker-thread → queue → Tk poll; most `test_*_voice` helpers are threaded;
  list-form subprocesses everywhere in first-party code (no `shell=True`);
  Fernet is proper authenticated encryption; most requirements are `==`-pinned;
  MCP log history is bounded.

---

## 4. Findings register

### High

| ID | Finding | Evidence | Fix direction |
|---|---|---|---|
| A1 | REST API is unauthenticated and bound to `0.0.0.0:9031` by default; anyone on the LAN can make the machine speak arbitrary text and burn CPU/GPU. The multiprocessing starter hardcodes `0.0.0.0` and ignores `api.host`. | `api/api.py:293-314`, `core/config_manager.py:139-143`, `core/api_manager.py:58,61` | Default bind `127.0.0.1`; add host field to Settings; add token check + text/body limits + rate limit; honor host in both starters |
| A2 | Two independent API lifecycles (subprocess auto-start vs multiprocessing from Settings). Settings **Stop** only stops the multiprocessing one — the auto-started server keeps serving while UI says stopped. Settings "Enable API Server" checkbox is read by neither starter. | `VibeType.py:28-60`, `core/api_manager.py:12-43`, `gui/settings_window.py:1110,1312` | One lifecycle owner (the `VibeType.py` subprocess); Settings buttons control that instance; delete or wire the Enable flag |
| A3 | Overlapping sessions corrupt each other: a new dictation can start while the previous is still enhancing/transcribing, and all sessions share fixed `temp_recording.wav`, `<base>_enhanced.wav`, `transcription_output.txt`. | `core/app_state.py:198,380-383`, `core/audio_capture.py:160`, `core/transcription.py:35` | Per-session temp files (UUID) or a processing lock + snapshot copy before processing |
| A4 | Failed capture silently re-transcribes the *previous* dictation: device-open errors are swallowed, "Recording saved" still prints, and processing unconditionally transcribes whatever `temp_recording.wav` already holds. | `core/audio_capture.py:131-157`, `core/app_state.py:198,203` | Capture returns success/failure + fresh filename; processing aborts on capture failure |
| A5 | Transcription failures are error *strings*, gated by `"error" not in text.lower()` — a real transcript containing the word "error" is silently discarded; empty transcripts vanish the same way. | `core/transcription.py:31,39,41,75,77,79`, `core/app_state.py:206` | Typed result/exception from `transcribe_audio`; surface failure in status/UI |
| A6 | Privacy toggles don't gate: `enable_microphone` and `enable_hotkeys` have **zero readers in `core/`** (recording/hotkeys work regardless); `local_only_mode` doesn't gate the main AI call, OpenAI TTS, or downloads. Verified by grep. | `gui/settings_window.py:430,435-436,1392-1394`; no `core/` hits | Enforce in `toggle_dictation`/`start_hotkey_listener`/`get_ai_response`, or remove the toggles |
| A7 | Config save is non-atomic: file is truncated then written in place; a crash mid-write corrupts it and the next load silently returns full defaults, then the next save permanently overwrites the remains. | `core/config_manager.py:179-180,159-160` | Write temp file + `os.replace()`; keep a `.bak` |
| A8 | Opening Settings blocks the UI thread for seconds (PyAudio init ×3–4, SAPI voices up to 10 s, Kokoro ONNX init, Ollama request that pops a modal error during construction) — after `grab_set()`, with no try/finally cleanup if construction throws. | `gui/settings_window.py:44-47,103-109,354-369,559-571`, `core/config_manager.py:33-42,135` | Lazy per-tab init, background enumeration, try/finally to release grab |
| A9 | Settings **Cancel** bypasses cleanup: the button captured the original `window.destroy` before `_cleanup_and_destroy` was assigned, so cancelling leaves the mic level-meter thread running (mic stays open) and the MCP log callback firing into a dead window. Verified `settings_window.py:1415` vs `:1427`. | `gui/settings_window.py:1415,1419-1428` | Bind Cancel after override, or to `_cleanup_and_destroy` directly |
| A10 | Opening Settings can destroy good saved values, and Save persists the damage: Ollama model → literal `"No models found"`, Kokoro voice forcibly reset to `voices[0]`/failure placeholder, Piper voice reset/`"N/A (single voice model)"`, output device → `null`/`-1` (mic got a guard; speaker didn't). | `gui/settings_window.py:354-369,569-587,752-771,1379` | Guard every dropdown save like the mic guard (`:1382-1386`); never persist placeholders |
| A11 | `whisper_model` has no Settings UI (hand-edit JSON + place `.bin`), and top-level `language` is dead config: nothing reads it, whisper-cli is hardcoded `-l en`. Non-English dictation cannot be configured at all. | `core/config_manager.py:131,137`, `core/transcription.py:23,48,89`; 0 hits in settings UI | Add Whisper model dropdown (list actual `ggml-*.bin` files) + language dropdown wired to `-l` (incl. `auto`) |
| A12 | Tray **AI Mode** submenu is a dead control: it writes `config['ai_mode']` which nothing in core reads; real mode comes from unsettable `active_prompt` (default `Chat`) and prompt keys (`Summarize/Explain/Correct/Chat`) that don't match the tray labels. | `gui/tray_app.py:53,206-224`, `core/app_state.py:211,329`, `core/ai.py:47-53` | Wire tray to the real mode key, or remove the submenu |
| A13 | Logging is unwired: `core/logging_utils.configure_logging()` has **zero callers** (verified); 137 `print()` vs 84 `logger` calls in the main tree; where logs go depends entirely on launch method. This is why so many failures above are invisible. | `core/logging_utils.py`, `VibeType.py` (no call) | Call `configure_logging()` in `main()`; route pipeline prints through `logger` |
| A14 | Requirements drift: three UTF-16 files, canonical `requirements.txt` missing `langdetect`/`fugashi`/`unidic` (fresh install risks Kokoro import failure), `torch==2.3.1+cu118` without its index URL, `mcp>=1.1.0` unpinned, and the pinned set doesn't reproduce the working `.venv` (cu121/Flask 3.1.2). | `requirements*.txt`, `full_requirements.txt`, `kokoro_tts/kokoro_tts.py:13` | One UTF-8 canonical file (+ separate `requirements-zipvoice.txt`), add missing pins, pin `mcp`, add `pytest` |
| A15 | Packaging is broken: `VibeType.spec` is **gitignored/untracked**, references nonexistent paths (`models/ggml-*.bin`, `bin/whisper/main.exe`), omits `bin/speech_cpp/`, `models/enhance/`, `models/whisper/`, Kokoro models — a packaged build would not run dictation or enhancement. | `VibeType.spec:16-28`, `.gitignore:139` | Fix `datas` paths, add the new trees, un-ignore `*.spec`, drop the contradictory one-file+COLLECT combo |
| A16 | Tests are red and thin: `unittest discover` runs 12 tests — 1 ERROR (only settings-UI test can't find its Save button), 3 silently skipped (bare-function tests), no pytest/CI. Zero coverage of all 2026-12-20 code (capture fallback, enhancement, transcription, symbol mapper). | `tests/`, verified by running discover | Fix `test_prompts`, make perf tests discoverable or add pytest, add tests for mapper/transcription/enhance/hotkeys |

### Medium

| ID | Finding | Evidence | Fix direction |
|---|---|---|---|
| B1 | No timeout on whisper subprocess (enhance has 300 s); a wedged GPU/driver pins "Transcribing" and the non-daemon processing thread forever, hanging exit. | `core/transcription.py:61`, `core/audio_enhance.py:94`, `core/app_state.py:382` | `timeout=` on both, processing thread `daemon=True` |
| B2 | No VAD or decoding knobs (beam/temp/threads/prompt/no-speech threshold) for whisper-cli; leading/trailing noise is fully decoded — the classic hallucination regime on a far-field mic. | `core/transcription.py:44-57` | Expose `--vad` (needs Silero model), beam, threads via config; sensible noisy-mic defaults |
| B3 | `_processing_task` has no `try/finally`: any raise (AI failure re-raise, `load_config` crash) leaves tray stuck on "Transcribing"/"Speaking" forever. Status callback exceptions from worker threads can also kill it. | `core/app_state.py:171-179,196-230` | Wrap task body in try/finally resetting status to Idle |
| B4 | Record-thread races: bare `stream.read()` (overflow raises mid-dictation, unlike meter/test paths), 2 s stop-join warning-only, and `stop_recording_event.clear()` on next start can resurrect a zombie recorder thread writing into the old session. | `core/audio_capture.py:141-142,163-180` | `exception_on_overflow=False` everywhere; per-session events; join-or-abandon semantics |
| B5 | No gain normalization (AGC) or silence trim anywhere; quiet far-field speech stays quiet, loud peaks clip in int16. The main quality lever left for this mic. RE-USE also still defaults off. | `core/audio_capture.py:141-143`, `core/audio_enhance.py:63-70` | RMS-normalize to a target (e.g. −20 dBFS) in enhance step; trim leading/trailing silence |
| B6 | Device selection is positional indices: stale index silently records from a *different* mic; out-of-range falls back to arbitrary device 0; Settings has no Refresh button (replug = reopen Settings); same mic appears 2–3× (MME/WASAPI/DS) with no default marking. | `core/audio_capture.py:19-22,114-120`, `core/config_manager.py:38-40`, `gui/settings_window.py:103-109` | Store device by name+hostAPI with index fallback; mark system default; add Refresh |
| B7 | `load_config()` opens a fresh `PyAudio()` on **every** call (~36 call sites; ≥5 per dictation) just to compute the default-input fallback, and the constructor is outside the try — audio-subsystem failure crashes config loading, sometimes mid-dictation. | `core/config_manager.py:33-42,135` | Compute default lazily/once and cache; never let audio probing break config reads |
| B8 | Config merge pitfalls: deleted keys resurrect from defaults; type mismatches raise uncaught `TypeError`; shallow-copy mutation; decrypt failures propagate out of `load_config` (only `FileNotFoundError`/`JSONDecodeError` caught). | `core/config_manager.py:44-51,151-165` | Validate/coerce merged types; broaden load guards with a visible warning |
| B9 | Encryption weaknesses: Fernet key stored plaintext beside `config.json` (backing up the folder defeats it), `encrypt()` silently returns plaintext on failure, `decrypt()` returns input unchanged on failure, corrupt key file crashes import, only 3 fields covered. | `core/encryption.py:8-51`, `core/config_manager.py:12-16` | DPAPI/Keyring storage; fail loudly; cover all credential-shaped fields |
| B10 | MCP loopback has no auth and no Host/Origin/DNS-rebinding validation (FastMCP `transport_security=None` disables it); custom `/speak*` routes bypass session checks — any local process or browser simple-request POST can trigger speech. Env vars named `VIBETYPE_API_*` carry *MCP's* bind values, with a latent fallback to `api.host=0.0.0.0`. | `MCP/vibetts_mcp_server.py:108-115,195-253,257-272`, `MCP/manager.py:59-64` | Enable transport security/allowed hosts; rename env contract to `VIBETYPE_MCP_*`; never fall back to `api.host` |
| B11 | No size/rate/concurrency limits on API or MCP: unbounded text length, batch size, per-request speak threads, unbounded TTS queue — docs claim 429 backpressure that doesn't exist. Speed params are parsed before validation (uncaught 500s). | `api/api.py:135-250`, `MCP/vibetts_mcp_server.py:86-104`, `core/tts.py:652` | Caps + validation before use; bounded queue; implement or delete the 429 claim |
| B12 | Orphan risk remains on crash/hard-kill: no `atexit`/signal handling or Windows Job Object; next launch's auto-start then fails to bind 9031/9032. (Clean Exit/Restart are fixed.) | `VibeType.py:46-54`, `MCP/manager.py:67-75` | Job Object with `KILL_ON_JOB_CLOSE`, or atexit tree-kill + port pre-flight check |
| B13 | Four documented hotkeys can never fire with stock defaults: `summarize_text`, `correct_text`, `interrupt_speech` aren't in the listener's action map, and `speak_clipboard` (handler) ≠ `speak_from_clipboard` (config/docs) key mismatch. Verified in `core/hotkey_handler.py:48-56`. | `core/config_manager.py:57-68`, `docs/FEATURES.md:9-18` | Bind the missing actions (handlers exist in `app_state.py`); fix key name with back-compat alias |
| B14 | Save-path hazards: Settings saves the config snapshot from window-open wholesale (tray changes made meanwhile are clobbered); `IntVar` fields crash Save with `TclError` if cleared (partial writes already done); `set_mcp_auto_start` load+saves twice per save. | `gui/settings_window.py:44,127,1314,1317,1387,1405-1407` | Reload-and-merge at save; validate ints; single save |
| B15 | "Please restart after Save" dialog is wrong both ways: mic/output/TTS/enhance/injection/hotkey-provider changes actually apply immediately, while hotkeys/theme/API-auto-start genuinely need restart — and the dialog offers no Restart button. | `gui/settings_window.py:1408`, `core/hotkey_handler.py:84-92` | Accurate per-setting messaging + a Restart button in the dialog (reuse tray `_restart`) |
| B16 | Tray gaps for a tray-only app: no stop-speaking item (only obscure Ctrl+Alt+I), no dictation start/stop, no mic/speaker/provider quick-switch, no API/MCP status, no left-click action, Help links to the wrong GitHub repo. | `gui/tray_app.py:196-215` | Add Stop Speaking + Dictation toggle items; fix Help URL; show server status in menu |
| B17 | Dead parallel UI: `gui/main_window.py` (281 lines, stub save, obsolete config keys), empty `gui/tray_icon.py`, duplicate `AppState` class, three stale settings-window copies in-tree. | `gui/main_window.py`, `gui/tray_icon.py`, `core/app_state.py:337-366` | Delete or move to `dev/`; one settings UI, one theme impl, one prompt schema |
| B18 | Enhancement failures are silent fallback: missing binary/model/exit errors only print to console — user enabled RE-USE and gets raw audio with no UI signal. | `core/audio_enhance.py:77-104`, `core/app_state.py:200-202` | Surface in status overlay/log panel; mark Settings checkbox unavailable when binaries missing |
| B19 | Temp artifacts accumulate forever and hold private audio: `temp_recording.wav` and `*_enhanced.wav` are never deleted; transcript filenames have 1-second resolution (same-second saves overwrite). | `core/app_state.py:198-219`, `core/transcript_saver.py:62-63` | Delete per-session temps after processing; add microseconds/UUID to transcript names |
| B20 | Repo hygiene: 21 modified + 14 untracked entries include load-bearing new source (`audio_enhance.py` etc. — a fresh clone of HEAD lacks today's features); `tmp_ollama_*` files are tracked; `.venv_zipvoice/` (5.6 GB) is not gitignored ("one `git add .` away"); root littered with `tmp_*` logs/wavs. | `git status`, `.gitignore` | Commit the fix set; `git rm --cached tmp_ollama_*`; ignore `.venv_zipvoice/` + `tmp_*`; delete snapshots |

### Low

| ID | Finding | Evidence |
|---|---|---|
| C1 | `clipboard_privacy` overpromises ("disable **all** clipboard"): text injection uses pyperclip directly and still lands transcripts on the clipboard; transcripts always save to disk plaintext regardless of privacy toggles. | `core/text_injection.py:21-43`, `core/transcript_saver.py:54-73` |
| C2 | Provider-config gaps: Cohere unreachable from GUI (and `core/ai.py` only reads Ollama anyway); OpenAI TTS `model` hardcoded `tts-1` in core; SAPI has no Enabled checkbox (silent no-speech trap); ZipVoice advanced keys have no UI. | `gui/settings_window.py`, `core/tts.py:397,510`, `core/ai.py:38-41` |
| C3 | `tray_icon` attribute races: never initialized in `__init__`, read by status callbacks that can fire before the tray thread assigns it (`AttributeError` window); tray-thread config writes race UI-thread writes. | `gui/tray_app.py:25-50,90,164-224` |
| C4 | Execution-provider string handling: any non-`"CPU"` value (typo/lowercase) silently selects GPU; transcription reads provider from `hardware.*` while a top-level key would be ignored. | `core/transcription.py:24,53-57,90` |
| C5 | Resampling to 16 kHz uses `np.interp` with no anti-aliasing (aliasing folds high-freq noise into the speech band). | `core/audio_enhance.py:54-60` |
| C6 | API port fallbacks diverge (5000 in `api_manager`/settings vs 9031 default) — today masked by deep-merge, but three sources of truth. API/MCP panes lack host fields; MCP test buttons use stale window-open config; test/poll calls block the Tk thread; API status poller multiplies chains per click. | `core/api_manager.py:21,70`, `gui/settings_window.py:127,1121-1155,1213-1304` |
| C7 | Docs drift: enhancement feature undocumented in FEATURES/README (changelog addendum needed); API port never stated; runtime config path (`~/.VibeType/config.json`) undocumented (in-repo `config/config.json` is a stale stub); no fresh-clone instructions for models/binaries or recreating `.venv_zipvoice`. | `docs/FEATURES.md`, `README.md`, `config/config.json` |
| C8 | Error-detail leakage: API returns `str(e)` details in JSON; spoken text (truncated) and full Kokoro chunk text land in logs streamed to GUI/console; legacy tracked `config/config.json` has a `api_key` field outside the encryption allowlist. | `api/api.py:37-41`, `core/tts.py:677`, `kokoro_tts/kokoro_tts.py:170` |
| C9 | MCP stdio server duplicates HTTP tools with drifted error semantics; dead duplicate `set_mcp_auto_start` (two signatures, same name) is a trap. | `MCP/vibetts_mcp_stdio_server.py`, `core/config_manager.py:185` vs `core/app_state.py:71` |
| C10 | Theme implemented three times with different "System" meanings (startup sv_ttk always-dark vs Settings vista/manual hex vs dead main_window string); status overlay is primary-monitor-only with fixed geometry; tray status icons for two states are pixel-identical. | `gui/theme_manager.py:17-21`, `gui/settings_window.py:49-100`, `gui/status_overlay.py:15-22` |
| C11 | subprocess `text=True` without `encoding=` in transcription/enhance leaves decoding to the locale default (the same class of bug as the cp1252 crash, now in stderr capture). | `core/transcription.py:61`, `core/audio_enhance.py:93` |
| C12 | Vendored ZipVoice utils contain `shell=True` (static git strings, outside first-party scope); `uvicorn` imported directly but only pinned transitively via `mcp`. | `zipvoice_tts/vendor/...`, `MCP/vibetts_mcp_server.py:6-7,270` |

---

## 5. Functional gaps (missing vs intended)

1. **Non-English dictation is impossible to configure** — `-l en` hardcoded, `language` config unread, multilingual Whisper models on disk unaddressable by name. (A11)
2. **No Whisper model picker** — the single biggest transcription-quality knob requires editing JSON and placing files with exactly the right names. (A11)
3. **Provider dead-ends** — Cohere configured nowhere in UI and unread in core; OpenAI TTS model fixed at `tts-1`; SAPI disable trap. (C2)
4. **Prompt schema fragmentation** — three incompatible prompt systems (defaults `prompt_templates`, tray `ai_mode`, Settings `Ollama.prompts`); only the last is live. (A12)
5. **Tray can't run the app** — no dictation toggle, no stop-speaking, no device/provider switching, no server status, no left-click action, wrong Help link. (B16, A12)
6. **No first-run experience** — tray-only with withdrawn root, Settings never auto-opens, hotkeys undiscoverable, Help points at another project, output device unpreselected. (B16, §4a of UI pass)
7. **No audio quality stage** — no AGC/gain, no silence trim, no VAD; RE-USE is the only cleanup and defaults off. (B5, B2)
8. **No fresh-clone story** — models/binaries gitignored with no fetch script or URLs; `.venv_zipvoice` recreation undocumented; PyInstaller spec broken. (A15, B20, C7)
9. **Privacy toggles are decorative** — microphone/hotkey/local-only toggles persist but don't gate the paths their labels describe. (A6, C1)

## 6. Improvement roadmap

### Phase 0 — Quick wins (hours, low risk) — ✅ Implemented 2026-12-20

- [x] Bind the 4 dead hotkeys + fix `speak_clipboard` → `speak_from_clipboard` (keep alias). (B13) — `core/hotkey_handler.py` now maps all 10 default actions (+ back-compat alias); verified coverage vs config defaults.
- [x] Fix Cancel button to run cleanup; initialize `self.tray_icon = None`. (A9, C3) — Cancel now defers to the overridden `destroy`; GUI smoke verified MCP callback cleared on Cancel.
- [x] Mirror the mic save-guard for output device (never persist `null`/`-1`). (A10)
- [x] Call `configure_logging()` in `VibeType.main()`. (A13) — rotating log now active at `~/.VibeType/logs/vibetype.log`.
- [x] Tray: add **Stop Speaking**, fix Help URL to this repo (`NemesisGuy/Vibe-Type`). (B16)
- [x] `.gitignore`: add `.venv_zipvoice/`, `tmp_*`; `git rm --cached tmp_ollama_*`; delete settings snapshots; `gui/main_window.py` → `dev/main_window_dead.py`; `gui/tray_icon.py` deleted. (B20, B17)

Verification: py_compile clean; GUI smoke (menu items, Cancel cleanup, tray_icon init); hotkey coverage check (0 missing); `configure_logging` creates log file; `unittest discover` unchanged from baseline (12 run, 1 pre-existing `test_prompts` error, 3 skipped).

### Phase 1 — Correctness & safety (days) — ✅ Implemented 2026-12-20 (see exceptions)

- [x] Per-session temp files (UUID) + post-processing cleanup; capture returns success/failure. (A3, A4, B19) — `core/audio_capture.py` now generates `recording_<ts>_<uuid>.wav` per session with a per-session stop event, `stop_capture()` returns path-or-None, processing runs under a lock and deletes session audio in `finally`.
- [x] Typed `transcription` result (no "error" substring gate); processing wrapped in try/finally status reset. (A5, B3) — `TranscriptionError` raised on all failures; `_processing_task` catches it and always returns status to Idle.
- [x] Subprocess timeouts (whisper 180 s, enhance already 300 s); daemon processing thread. (B1)
- [x] Atomic config save (temp + `os.replace` + fsync); lazy/cached default-device probe in `load_config`. (A7, B7)
- [x] Enforce privacy toggles: `enable_microphone` gates `toggle_dictation`, `enable_hotkeys` gates the listener, `local_only_mode` blocks non-local Ollama endpoints in `get_ai_response`. (A6)
- [x] Settings guards: tray-side construction failure cleanup (grab release + stray-window destroy + error dialog), placeholder guards for Ollama/Kokoro/Piper/output, accurate restart messaging with a **Restart now** button in the save dialog. (A9, A10, B14, B15) — **Deferred:** full lazy tab construction and reload-merge-on-save (construction still eager; heavy calls are now guarded/quiet, e.g. Ollama refresh no longer pops a modal during construction).
- [x] Whisper model dropdown (enumerates `models/whisper/ggml-*.bin`) + language dropdown wired to `-l` incl. `auto`; beam/threads config plumbed. (A11)
- [x] API: single lifecycle owner (`core/api_manager.py` subprocess; Settings Start/Stop/Restart and tray Exit/Restart all operate on it); default bind `127.0.0.1` (+ live config migrated, host/token fields in Settings, host honored by both starters); optional `api.token` (X-API-Key, env-passed); text/speed validation + length caps. MCP: loopback transport security (allowed hosts/origins) + `VIBETYPE_MCP_*` env rename (no fallback to `api.host`) + host/port fields in Settings. (A1, A2, B10, B11)
- [x] Requirements: one UTF-8 canonical `requirements.txt` (144 lines, cu121 index, `mcp==1.16.0`, adds waitress/uvicorn/starlette/langdetect/pytest) + `requirements-zipvoice.txt` freeze; deleted `full_requirements.txt`/`requirements-py311.txt`. (A14)
- [x] Fix and track `VibeType.spec` (one-folder; correct `bin/whisper_new/`, `bin/speech_cpp/`, `models/whisper|enhance|kokoro|piper|asr/` datas; `*.spec` un-ignored). (A15)
- [x] **PyInstaller build run and smoke-verified (2026-12-20):** `dist/VibeType/VibeType.exe` (~12 GB dist incl. all Piper voices — trim voices/models for release) starts tray + frozen API/MCP children (`--vibetype-api`/`--vibetype-mcp` entry flags dispatched before heavy imports in `VibeType.py`) on loopback 9031/9032. Required `collect_data_files` for `kokoro_onnx`, `misaki`, `language_tags`, `espeakng_loader` (each found via frozen tracebacks). ZipVoice still needs the external `.venv_zipvoice`.
- [x] Tests: `test_prompts` fixed (Save button text), perf-monitor tests made discoverable, new suites for symbol mapper, transcription, audio enhance, hotkey handler, config manager, audio capture devices — **61 tests pass** via `unittest discover`. (A16) — pytest/CI still to add.

### Phase 2 — Transcription & audio quality (the noisy-mic program) — ◐ Partially implemented 2026-12-20

- [x] Gain normalization to −20 dBFS RMS (capped +12 dB, peak-limited) and leading/trailing silence trim in the enhance step; anti-aliased resampling. (B5)
- [x] Decoding knobs plumbed: language (incl. `auto`), beam size, threads config keys forwarded to whisper-cli. (B2) — **Deferred:** temperature.
- [x] **VAD implemented** via whisper-cli's built-in Silero VAD (`ggml-silero-v5.1.2.bin`, 885 KB, MIT) behind `audio.whisper_vad` toggle (default off; evaluated WebRTC VAD first — pip only ships an sdist here, needing an MSVC build, so the zero-dependency whisper.cpp path won). (B2)
- [x] Device identity by name + host API for **both microphone and output** (persisted on save, resolved at use time, index as fallback); output preselects the system-default device when the saved one is gone; Refresh buttons on both device dropdowns. (B6)
- [x] Tray quick control: **Toggle Dictation** item (plus Stop Speaking from Phase 0). (B16) — **Deferred:** device/provider submenus, server-status dots.
- [x] First-run welcome (2026-12-20): very first launch shows a welcome dialog offering to open Settings (lands on the Audio I/O tab for mic/speaker setup) instead of silently hiding in the tray. (Gap 6) — full guided checklist window still deferred.
- [x] **Parakeet evaluated and integrated** (2026-12-20): speech.cpp Parakeet TDT 0.6B v3 Q8_0 beat whisper-small on noisy synthetic clips (12.6% vs 18.9% mean WER) at ~10× speed (0.9 s vs 8.9 s); RE-USE enhancement hurt Parakeet (15.3%) and was neutral for Whisper. Integrated as opt-in `audio.stt_engine: parakeet` with Whisper fallback. Full results: [PARAKEET_EVAL.md](PARAKEET_EVAL.md). (B2)

### Phase 3 — Structural polish — ◐ Partially implemented 2026-12-20

- [x] **Incremental monolith relief (2026-12-20):** mic level meter extracted to `gui/mic_level.py` (`MicLevelMeter` class, behavior verified by GUI smoke); theme "System" semantics unified between `theme_manager` and Settings; dead `prompt_templates` defaults removed and legacy tray mode names migrated to the real prompt keys in `load_config`. (B17, C10) — **Deferred:** full per-tab split of the remaining ~1,350-line `create_settings_window` (closure-heavy; high regression risk for its value — do it as its own dedicated refactor with the test suite as guardrail).
- [x] Migrate `print()` → `logger` in transcription/audio_capture/hotkey_handler (app_state prints remain). (A13)
- [x] `faulthandler` enabled at startup (native-crash stacks in logs) + `atexit` child cleanup registered in the tray app. (B12, crash investigation)
- [x] **Windows Job Object kill-on-close** (`core/process_job.py`): API/MCP children are assigned to a job so they die with the app even on hard kill/crash — verified experimentally (hard-killed parent, assigned child terminated by OS). (B12)
- [ ] DPAPI-backed credential storage; broaden encryption coverage. (B9) — deferred (`api.token` added to the Fernet allowlist meanwhile).
- [ ] Packaged-build UX: optional model downloads on first run instead of bundling ~3 GB of models. (A15) — deferred.
- [ ] About/version in tray; open-logs/config/history shortcuts; copy-last-transcript. (B16) — deferred.

**Known open bug (2026-12-20):** intermittent hard crash during Kokoro read-aloud — see `know_fixed_bugs_to_avoid.md` §15. Mitigated with faulthandler diagnostics; root cause unproven (standalone repros pass).

**Storage map (no SQLite anywhere):** settings live in JSON at
`~/.VibeType/config.json` (secrets Fernet-encrypted, key DPAPI-wrapped in
`vibetype.key.dpapi` since 2026-12-20); analytics in `analytics.json`;
logs are `~/.VibeType/logs/vibetype.log` (rotating) plus per-dictation
`transcript_*.txt` files in the same folder; ZipVoice prompt cache under
`~/.VibeType/cache/`. The in-repo `config/config.json` is a stale legacy stub
— the runtime path above is the real one.

---

## 7. Appendix

**Verification notes.** Spot-checked independently: `enable_microphone`/`enable_hotkeys`
have zero readers in `core/`; `configure_logging()` has zero callers in
`VibeType.py`; hotkey action map binds 7 keys with the `speak_clipboard`
mismatch (`core/hotkey_handler.py:48-56`); Settings Cancel binds the
pre-override `destroy` (`gui/settings_window.py:1415` vs `:1427`). Test suite
state was reproduced by running `unittest discover` (12 run, 1 error, 3 skipped).

**Limitations.** Static audit only — no servers were attacked, no packaging
build was attempted, and severity ratings reflect this single-user desktop
context (a LAN-trusted home network lowers A1's practical risk; the fix is
still a one-line default change).

**Fixed on 2026-12-20 (not findings):** mic dropdown + Test Mic, live level
meter, WASAPI native-rate fallback, RE-USE enhancement toggle, Whisper model
path + `--gpu` flag, tray Restart + clean Exit child-stopping, UTF-8 stdio,
symbol-to-words mapper — see `know_fixed_bugs_to_avoid.md` entries 8–14.
