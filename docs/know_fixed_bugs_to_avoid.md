# Known Fixed Bugs To Avoid

This document serves as a reference for subtle, hard-to-debug issues that have been fixed in the past. Review this before making major changes to the application's core architecture.

---

### 1. Catastrophic G2P Failures in Kokoro TTS for English

- **Symptom:** A series of cascading, difficult-to-diagnose errors when synthesizing English text with Kokoro TTS, including:
    1.  `TypeError: unsupported operand type(s) for +: 'NoneType' and 'str'` originating deep inside the `misaki` library.
    2.  `AttributeError: 'str' object has no attribute 'phonemes'` when trying to process the G2P result.
    3.  `WARNING: G2P produced empty output for text: ...`

- **Root Cause:** This was a complex issue with multiple layers of failure:
    1.  **Internal Library Bug:** The version of the `misaki` library used has an internal bug in its English G2P (`en.G2P`) that causes it to fail on certain valid inputs, leading to the `NoneType` error.
    2.  **Incorrect API Assumptions:** Multiple incorrect assumptions were made about the `misaki` API during attempts to fix the initial bug. The `en.G2P` engine, when it works, returns a single `str`, not a list of token objects. Attempts to treat it like a list of objects caused the `AttributeError`.
    3.  **Faulty Workarounds:** Attempts to bypass the internal bug by using other `misaki` methods (like `.tokenize()` and the non-existent `.phonemize()`) were based on incorrect understandings of the library's API and led to further errors or empty output.

- **Solution:** The final, robust solution was to radically simplify the approach. The `_synthesize_chunk` method now does the following:
    1.  It calls the `g2p_engine(text)` directly, as it is the intended use.
    2.  This entire call is wrapped in a broad `try...except Exception` block.
    3.  If the `g2p_engine` fails for **any reason** (including the internal `NoneType` bug), the exception is caught, logged, and the synthesis for that chunk is safely aborted by returning `None`.

- **Lesson:** When a third-party library exhibits buggy or unpredictable behavior internally, do not try to replicate or work around its internal logic. The most stable and robust solution is to **isolate the faulty call** and **wrap it in a protective exception handler**. Accept that it will sometimes fail and ensure that failure does not crash the entire application.

---

### 2. Incorrect Phonemization for Non-English Kokoro TTS

- **Symptom:** Kokoro TTS would produce garbled or incorrect audio for languages other than English.

- **Root Cause:** The initial implementation used a tokenizer designed **only for English**. The `kokoro-onnx` library is only responsible for the final audio synthesis from phonemes, not the phoneme generation itself.

- **Solution:** The `misaki` library was integrated, which provides different grapheme-to-phoneme (G2P) pipelines for each supported language. The application now uses the correct `misaki` pipeline based on the detected or selected language.

- **Lesson:** When working with multi-stage AI models, ensure you are using the correct, officially supported tool for each stage of the pipeline. For Kokoro, the process is: **Text -> `misaki` (Phonemizer) -> Phonemes -> `kokoro-onnx` (Synthesizer) -> Audio**.

---

### 3. Japanese TTS Failing with `RuntimeError: Failed initializing MeCab`

- **Symptom:** When attempting to use a Japanese voice, the application would crash with a `RuntimeError` indicating that `MeCab` could not be initialized.

- **Root Cause:** The `misaki` library's Japanese phonemizer (`ja.JAG2P`) requires a MeCab dictionary. The required `unidic` package was not being installed and downloaded correctly.

- **Solution:** The `unidic` package was added to `requirements.txt`. The documentation now instructs the user to run `python -m unidic download` to ensure the dictionary is present.

- **Lesson:** When integrating a new library, especially one that supports multiple languages, it is crucial to check for any language-specific dependencies.

---

### 4. Silent Crash at Startup on Windows

- **Symptom:** The application crashes instantly upon startup with no Python traceback or error message.

- **Root Cause:** A low-level C-based conflict between the Windows COM library (used for SAPI TTS) and the `tkinter` GUI event loop.

- **Solution:** The COM library must be initialized with a GUI-compatible, apartment-threaded model (`pythoncom.COINIT_APARTMENTTHREADED`) *before* the `tkinter` main loop is started.

- **Lesson:** Any library that interacts with low-level Windows APIs (especially COM) must be treated with extreme caution in a GUI application. Always check for thread-safe initialization options.

---

### 5. Intermittent 'No text selected' Bug in Clipboard/Selection

- **Symptom:** Sometimes, when using the 'Read Selected Text' hotkey (Ctrl+R), the system would say "No text selected" even though text was highlighted.
- **Root Cause:** The clipboard update after Ctrl+C was not always immediate, especially in some editors or with large selections. The system would read the clipboard too soon and get an empty or stale value.
- **Solution:** The selection logic now polls the clipboard for up to 0.5 seconds, logging both the raw and sanitized selection. If the selection is empty or whitespace, it falls back to the previous clipboard content. This greatly reduces false negatives.
- **Lesson:** Always allow for asynchronous clipboard updates and log both the raw and processed values for debugging.

---

### 6. Overlapping Audio in Batch Speech

- **Symptom:** When using the `speak_batch` tool or the `/speak_batch` endpoint, multiple audio segments would play simultaneously instead of sequentially.
- **Root Cause:** The `/speak_batch` endpoint was being called with parallel requests, and the underlying TTS worker thread (`_tts_worker` in `core/tts.py`) processed items from the `tts_queue` without a mechanism to ensure one speech task finished before the next one started.
- **Solution:** A `threading.Lock` (`tts_playback_lock`) was introduced in `core/tts.py`. The `_tts_worker` now acquires this lock before processing a text from the queue and releases it only after the audio playback is complete. This enforces sequential, one-at-a-time processing of all TTS tasks, including those from the `/speak_batch` endpoint.
- **Lesson:** When a worker thread consumes from a queue to perform I/O-bound tasks that must not overlap (like audio playback), use a lock to serialize the execution of the task itself.

---

### 7. Faulty Phoneme Generation Endpoint

- **Symptom:** The `mcp_vibetts_mcp_phonemes` tool or direct calls to the `/phonemes` endpoint would fail, return incorrect data, or cause server errors.
- **Root Cause:** The endpoint handler in `MCP/vibetts_mcp_server.py` contained unstable, experimental code (including module reloading) and was not correctly wired to the robust, multi-language phonemizer (`KokoroTTS.phonemize_text`) available in `core/tts.py`.
- **Solution:** The `/phonemes` endpoint handler was rewritten to directly call `core.tts.kokoro_tts_instance.phonemize_text()`. This ensures that all phoneme generation requests are processed by the correct, stable, and fully-featured implementation that leverages the `misaki` library for accurate G2P conversion across all supported languages. The unstable reloading code was removed.
- **Lesson:** Ensure that high-level tool wrappers and API endpoints correctly delegate to the core application logic where the stable, tested implementation resides. Avoid duplicating or creating partial, experimental implementations at the API layer.

---

### 8. Microphone Selection Missing from Settings (Audio I/O Tab)

Everything below was found and fixed in one session on 2026-12-20.

- **Symptom:** The Audio I/O settings tab only offered the TTS output speaker. There was no way to choose the microphone, even though dictation depended on it.
- **Root Cause:** The backend always supported selection via the top-level `input_device_index` config key (read by `core/audio_capture.py` on every recording), but `gui/settings_window.py` never built an input dropdown. The only mic UI was a stub (`# ... (mic widgets) ...`) in the unused `gui/main_window.py`.
- **Solution:** Added `get_input_devices()` and `test_input_device()` to `core/audio_capture.py`, and a "Microphone (Input)" frame (dropdown + Test Mic button) to the Audio I/O tab. Saving persists the top-level `input_device_index`, guarded so saving unrelated settings while nothing is selected never clobbers a previously saved mic. If the saved index no longer exists, the dropdown falls back to the system default mic.
- **Lesson:** Device indices are unstable (they shift when devices are plugged/unplugged and the same hardware appears once per host API), so a saved index may be stale or point at a different device type entirely — the UI must degrade gracefully. Keep a single source of truth: the config key the recording code actually reads.

---

### 9. WASAPI Input Devices Reject 16 kHz (`Errno -9997 Invalid sample rate`)

- **Symptom:** Selecting a WASAPI microphone entry (e.g. the FHD camera mic at index 41, 48000 Hz native) failed to open/test/record, while the same mic via MME worked. This also broke the new level meter for that device.
- **Root Cause:** WASAPI device entries accept only their native sample rate. Requesting 16000 Hz raises `OSError: [Errno -9997] Invalid sample rate`.
- **Solution:** `core/audio_capture.py` gained `_open_input_stream()`, which retries at the device's `defaultSampleRate` when the requested rate is rejected. It is now used by the mic test, the level meter stream, and dictation recording; the WAV header is written with the *actual* rate (whisper-cli resamples internally, so 48 kHz recordings transcribe fine).
- **Lesson:** Always open audio devices defensively with a native-rate fallback. The same physical microphone appears multiple times in the enumeration (MME / WASAPI / DirectSound) with different capabilities and rates.

---

### 10. No Live Microphone Level Indicator

- **Symptom:** There was no way to see levels coming in from the selected mic before pressing the dictation hotkey (a meter existed in an earlier iteration and had been lost).
- **Root Cause:** The old `gui/main_window.py` had mic-test scaffolding (`mic_test_thread`, `stop_mic_test`) but no implementation, and the current settings UI had nothing.
- **Solution:** Added a "Show live level" toggle, progress bar, and RMS/Peak dBFS readout to the Audio I/O tab. A worker thread streams levels from `iter_input_levels()` (new in `core/audio_capture.py`) through a `queue.Queue`; the Tk main thread polls it every 50 ms. Display uses fast-attack/slow-decay smoothing. The meter is off by default, restarts when the mic changes, and stops on toggle-off or window close.
- **Lesson:** Never configure Tk widgets from a worker thread — queue results and poll with `after()` on the UI thread. At native rates (48 kHz) chunks are ~21 ms, so unsmoothed per-chunk levels flicker uselessly near the noise floor.

---

### 11. Whisper Model File Not Found (`models\ggml-base.bin`)

- **Symptom:** Every dictation transcribed as `Error: Model file not found at ...\models\ggml-base.bin`, even though the model was on disk. Because the result string contains "error", `app_state._processing_task` silently discards it — nothing is injected and nothing is copied, with no visible failure.
- **Root Cause:** `core/transcription.py` built the path as `models/ggml-{model}.bin`, but the models actually live in the `models/whisper/` subdirectory.
- **Solution:** Path is now `models/whisper/ggml-{model}.bin`.
- **Lesson:** Verify bundled resource paths against the real on-disk layout. When a pipeline stage returns an error *string* (not an exception), the failure is invisible in the UI — always check the log's `Transcription result:` line.

---

### 12. whisper-cli `--gpu` Flag Unknown (Exits 0, No Output)

- **Symptom:** With `whisper_execution_provider: GPU`, transcription produced no output file and the app reported the misleading "Could not find the transcription output file". Running whisper-cli manually without the flag worked.
- **Root Cause:** The code appended `--gpu` assuming such a flag exists. This whisper-cli build uses the GPU by default and only offers `-ng/--no-gpu` to disable it. An unknown argument prints usage and exits with code 0 **without writing any output**.
- **Solution:** GPU provider now passes no flag; CPU provider appends `--no-gpu`.
- **Lesson:** Never assume CLI flags — check the bundled executable's usage output. Exit code 0 does not guarantee the expected artifact was produced; validate outputs, not just return codes.

---

### 13. cp1252 Console Crash on `→` When Reading Text Aloud

- **Symptom:** Read-aloud (Ctrl+Alt+R) on text containing `→` failed with `'charmap' codec can't encode character '\u2192'`, and the app process then vanished with no traceback and no shutdown log lines (its API/MCP child servers were left orphaned holding ports 9031/9032).
- **Root Cause:** With stdout redirected to a file, Python uses the locale encoding (cp1252 on Windows), which cannot encode many Unicode characters found in ordinary user text. Printing the selected text threw `UnicodeEncodeError` deep in the read-aloud path; the error handler's follow-up TTS attempt coincided with the process dying hard (no Windows crash event was recorded, so the exact native fault is unproven).
- **Solution:** `VibeType.main()` now reconfigures stdout/stderr to UTF-8 with `errors='backslashreplace'` at startup, so console logging can never throw on user text regardless of how the app is launched. Orphaned API/MCP processes must be killed before relaunching to free their ports.
- **Lesson:** Never print arbitrary user text without an encoding guarantee. When the process dies with no traceback, check for orphaned children and port holders before relaunching, and expect native-code faults to leave no Python evidence.

---

### 14. Symbols Garbled or Skipped When Read Aloud — ASCII-to-Words Mapper

- **Symptom:** Characters such as `→`, `★`, `√`, `≤`, curly quotes, and emoji were skipped or garbled by TTS engines when reading selected text aloud.
- **Root Cause:** Neither of the existing speech sanitizers (`_strip_markdown_for_speech`, `_strip_logs_for_speech` in `core/app_state.py`) handled Unicode symbols; raw text went straight to the engines.
- **Solution:** Added `map_symbols_for_speech()` in `core/tts.py`, applied centrally in `speak_text()` so every read-aloud path (dictation read-back, selection/clipboard reading, API, MCP) benefits. It maps digraphs (`->`, `=>`, `>=`, `&&`, ...) and symbols (arrows, `★`, `✓`, `°`, `€`, `≤`, backslash/underscore/pipe/hash/at, ...) to spoken words, normalizes curly punctuation to ASCII, and drops unknown symbols/emoji. Letters in **any** script are preserved (Japanese/Chinese/accented Latin pass through for the multilingual engines), and the mapping is idempotent. Only the spoken copy is mapped — text injected into documents is untouched.
- **Lesson:** Sanitize at the chokepoint (`speak_text`), not in each caller. In a multilingual TTS app, never strip non-ASCII *letters* — only map/drop *symbols*.

---

### 15. Intermittent Hard Crash During Kokoro Read-Aloud (Open Investigation)

- **Symptom:** The whole app process vanishes instantly during the first Kokoro synthesis chunk of a read-aloud (Ctrl+Alt+R) request — no Python traceback, no Windows crash event (1000/1001), no crash dump/WER report, and API/MCP children are left orphaned. Observed twice on 2026-12-20 (~12:34 and ~13:19): once right after a `charmap` encode error in the read path (see §13), once on a clean direct read of clipboard text. In both cases the last log line is Kokoro's phoneme output for the first chunk.
- **Root Cause:** Unproven. The same text, config, blended voice, and GTX 1080 Ti GPU were reproduced standalone twice (direct `core.tts.speak_text`) and survived. Leading hypothesis: an intermittent native fault in ONNX Runtime CUDA inference on this Pascal GPU, possibly under concurrent CUDA contexts (the API subprocess also loads Kokoro). An external `TerminateProcess` cannot be ruled out (that leaves no event/dump either).
- **Solution (mitigation, not fix):** `VibeType.main()` now enables `faulthandler`, so the next hard crash dumps all Python thread stacks to the stderr log — check the tail of `tmp_vibetype_stderr.log` / `~/.VibeType/logs/vibetype.log` for the `Fatal Python error` block and attach it to any bug report. If it recurs, try Kokoro execution provider = CPU (Settings → Hardware) to isolate the CUDA path. The durable fix would be running synthesis in a disposable worker subprocess so a native crash cannot take the tray app with it.
- **Lesson:** Native-code crashes in-process are indistinguishable from external kills without instrumentation. Enable `faulthandler` from day one, and treat "no traceback, no event log, orphans left behind" as the signature of a native fault, not an application bug.

---

### 16. Settings Test Buttons for Piper/OpenAI/SAPI Silent (Device Not Routed)

- **Symptom:** In Settings, Kokoro's Test Voice worked, but Piper's played nothing audible (engine initialized fine, per logs), OpenAI/SAPI tests appeared non-responsive, and ZipVoice's test took minutes with no feedback.
- **Root Cause:** Only Kokoro honored the selected output device. `PiperTTS.stream()` called `sd.play(samples, sample_rate)` with no device (and `_speak_piper`/`test_piper_voice` dropped `device_index` entirely), so Piper audio went to the Windows default device instead of the selected speaker. OpenAI tests played MP3 via simpleaudio (default device) with **no HTTP timeout**, and failures in SAPI/OpenAI test tasks only went to the log file — the UI gave no feedback at all. ZipVoice's minutes-long delay is its subprocess synth design (fresh torch/model load per test in `.venv_zipvoice`).
- **Solution:** `PiperTTS.stream()` accepts `device_index` and both callers pass it; OpenAI paths now request WAV with `timeout=30` and play via sounddevice on the selected device; Settings test buttons warn in-UI when no SAPI voice / no OpenAI key is configured, with notes that SAPI uses the Windows default device and ZipVoice's first test may take minutes.
- **Lesson:** A test button must exercise the same routing as the real speak path, and every silent failure needs a visible signal. When an engine "does nothing", check the log first — Piper's engine-ready log line followed by silence was the tell that playback, not synthesis, was misrouted.

---

### Debugging Tools

- **Phoneme Logging:**
  - You can now enable detailed phoneme logging for each TTS chunk (see kokoro_tts.py: SHOW_PHONEMES_IN_LOGS). This is invaluable for diagnosing G2P issues and understanding how text is being processed.

---

## Feature Suggestions

- **Automated Bug Reporting:** Add a feature to export logs and recent errors directly from the GUI for easier troubleshooting.
- **Log Export for TTS/Selection:** Allow users to save the raw/sanitized selection and phoneme logs for any session.
