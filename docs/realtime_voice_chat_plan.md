# Realtime Voice Chat Plan (Archived)

> **Status:** The realtime voice chat feature was removed in October 2025 due to stability concerns. This document remains for historical reference only.

## Objective
Design and implement a low-latency, fully local voice-chat pipeline that runs comfortably on a single NVIDIA GTX 1080 Ti.

## Target Stack Summary
- **VAD:** Silero VAD (PyTorch or ONNX export) for fast speech gating (<3 ms/frame on GPU, ~10 ms on CPU).
- **STT:** Silero STT (preferred for speed) or Faster-Whisper Tiny/Small (for accuracy-sensitive scenarios). The backend is selected at runtime via the `stt_backend` config field in `realtime_chat`. See [docs/API.md](API.md#realtime-voice-chat-configuration) for details.
- **LLM:** Qwen-3 0.5B served via Ollama; alternative llama.cpp/GGUF quantized models for lower latency.
- **TTS:** Kokoro 82M (already integrated) with streaming playback through existing MCP speak pipeline.

## Latency Budget (1080 Ti)
| Stage | Component | Estimated Latency |
|-------|-----------|-------------------|
| Audio gate | Silero VAD | 5–15 ms per 1 s chunk |
| Streaming STT | Silero STT | 10–40 ms per 1 s chunk |
| LLM response (short 20–30 tokens) | Qwen-3 0.5B | 300–500 ms |
| TTS synthesis | Kokoro 82M | 50–80 ms per 1 s generated |
| **Total round trip** |  | **~400–700 ms** |
| Optimized LLM (llama.cpp/guff) |  | **~200–350 ms** |

## Architectural Overview
1. **Capture Pipeline**
   - Extend `core/audio_capture.py` with a VAD gate that buffers 20–30 ms frames.
   - Trigger "speech start" when VAD > threshold for N frames; flush buffered pre-roll audio to STT.
   - Trigger "speech end" when VAD < threshold for configurable timeout.

2. **Streaming STT Service**
   - Implement `core/transcription_stream.py` with Silero STT incremental decoding.
   - Emit partial transcripts for live captions and final transcripts when speech ends.
   - Provide a config toggle (`stt_backend`) to switch between Silero STT and Faster-Whisper for accuracy or speed.

3. **Conversation Orchestrator**
   - New module `core/realtime_conversation.py` orchestrates state transitions.
   - Consumes transcript events and maintains dialog context using `core/app_state`.
   - Submits user utterances to the chosen LLM asynchronously; supports token streaming callbacks.

4. **LLM Backend Options**
   - Default: Ollama-hosted Qwen-3 0.5B (FP16).
   - Optional low-latency path: llama.cpp (GGUF Q4_K_M) or guff models via local server.
   - Abstract behind `core/llm_streamer.py` for interchangeable backends.

5. **Response Playback**
   - Stream tokens into sentence chunks (split on punctuation / token count threshold).
   - Feed each chunk to existing Kokoro TTS through `mcp_vibetts-mcp_speak_batch`.
   - Begin playback as soon as the first chunk is ready; continue enqueuing subsequent chunks.

6. **Concurrency Model**
   - Use `asyncio` event loop with task groups:
     - `audio_task`: microphone capture + VAD gating.
     - `stt_task`: consumes voiced frames, yields transcripts.
     - `conversation_task`: handles LLM requests and token streaming.
     - `tts_task`: sequentially plays LLM chunks.
   - Guard with bounded queues (size 1–2) to prevent backlog; drop or summarize when overloaded.

## Implementation Roadmap
1. **Prototype VAD + STT (Day 1)**
   - ✅ Implemented Silero VAD wrapper (`core/realtime/vad.py`).
   - ✅ Added Silero STT helper (`core/realtime/silero_stt.py`).
   - ✅ Built CLI demo (`dev/realtime_vad_stt_demo.py`) to print live transcripts for benchmarking.

2. **Integrate Streaming Transcription (Day 2)**
   - ✅ Created `TranscriptionStream` class with partial/final callbacks.
   - ✅ Added configurable switch between Silero STT and Faster-Whisper (see `core/realtime/faster_whisper_stt.py`).
   - ✅ Benchmarked `dev/realtime_vad_stt_demo.py --strategy faster-whisper` (successful high-accuracy transcripts).

3. **Conversation Orchestrator (Day 3)**
   - ✅ Implemented event-driven state machine via `RealtimeConversationManager` with explicit Idle/Listening/Thinking/Speaking transitions.
   - ✅ Conversation history now tracked with configurable turn + character budgets to keep prompts small-model friendly.

4. **LLM Backend Abstraction (Day 4)**
   - In progress: building reusable streamer interfaces (starting with `OllamaStreamer`) that expose async token generators for early TTS playback.
   - Added unit coverage in `tests/test_llm_streamer.py` to lock in prompt formatting and streaming behaviour.
   - `RealtimeConversationManager` now consumes optional streaming adapters and token callbacks ahead of the streaming TTS work.
   - TODO: add `LlamaCppStreamer`, `GuffStreamer` once Ollama path is stable.

5. **Streaming TTS Playback (Day 5)**
   - ✅ Added a sentence chunker that dispatches streaming tokens to the MCP speak callback with unit coverage in `tests/test_realtime_conversation.py`.
   - Monitor queue health and add fallbacks for timeouts (retry or shorten line).

6. **Telemetry & UX Polish (Day 6)**
   - ✅ Added a `🗣️ Realtime Chat` settings tab with session controls, logging, and routing toggles.
   - ✅ Implemented realtime latency tracker metrics with a settings panel refresh/reset UI.
   - ✅ Update GUI overlay with live status (listening/thinking/speaking).
   - Document configuration in `docs/API.md` and new README section.

## Risks & Mitigations
- **GPU saturation:** schedule STT and LLM sequential GPU access; allow STT on CPU when LLM busy.
- **Latency spikes:** use smaller LLMs or quantized models when backlog detected; prewarm TTS.
- **Accuracy trade-offs:** expose config toggles (`stt_backend`) to switch between Silero and Faster-Whisper for speed or accuracy.
- **Threading conflicts:** centralize capture loop to avoid multiple consumers of audio hardware.

## Next Steps
1. Baseline Silero VAD + Silero STT performance on the target machine.
2. Implement the transcription stream abstraction with partial/final events.
3. Build the conversation orchestrator hooking into the existing TTS pipeline.
