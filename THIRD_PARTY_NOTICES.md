# Third-Party Notices

VibeType bundles or downloads the following third-party software and models.
This file ships with releases (see `LICENSE` files alongside the models in
`models/enhance/` for the full RE-USE text).

## Bundled binaries (in `bin/`)

- **whisper.cpp** (`bin/whisper_new/whisper-cli.exe`) — MIT License.
- **speech.cpp** (`bin/speech_cpp/speech.exe`, ggml runtime) — MIT License.

## Bundled / downloadable models

- **Whisper GGUF models** (`models/whisper/ggml-*.bin`) — MIT License
  (OpenAI Whisper weights via ggml-org conversions).
- **Silero VAD** (`ggml-silero-v5.1.2.bin`) — MIT License.
- **Parakeet TDT 0.6B v3 GGUF** (`models/asr/`) — CC-BY-4.0 (NVIDIA weights,
  sakasegawa speech.cpp-layout conversion). Attribution: NVIDIA Parakeet TDT 0.6B v3.
- **NemotronLabs RE-USE GGUF** (`models/enhance/`) — OpenMDW-1.1 (NVIDIA).
  Redistribution permitted provided this license text and copyright notices
  are retained (copies in `models/enhance/LICENSE-*.txt`). Commercial use allowed.
- **Kokoro models** (`models/kokoro/`) — Apache-2.0 (hexgrad/Kokoro-82M).
- **Piper voices** (`models/piper/`) — **per-voice licenses vary** (see the
  release plan in `docs/V1_RELEASE_PLAN.md`); only voices with permissive
  licenses may be bundled in a public release. Character/cloned voices
  downloaded locally by users are not distributed with VibeType.
- **Pocket TTS** (optional engine, `core/pocket_worker.py`) — weights
  (kyutai/pocket-tts) are **not bundled**: users download them from
  Hugging Face with their own token under CC-BY-4.0 plus the gated-repo
  terms. The worker runs in a locally-created `.venv_pocket`.

## Python dependencies

Licensed per their own terms; see `requirements.txt`. Notable: PyTorch
(BSD-3-Clause), ONNX Runtime (MIT), Flask (BSD), FastMCP/mcp, pystray,
pynput, sounddevice/PyAudio, cryptography (Apache-2.0/BSD), sv_ttk (MIT).
