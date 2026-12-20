# VibeType

VibeType is a voice-driven coding and text manipulation assistant designed for seamless integration into your workflow. It uses local, privacy-focused tools for transcription (Whisper) and AI processing (Ollama) to turn your voice into code, commands, and corrected text.

## Core Philosophy

The goal of VibeType is to provide a powerful, hands-free interface for interacting with your computer, with a strong emphasis on:

*   **Local First:** Whenever possible, processing happens locally on your machine. Your voice and data never leave your computer unless you explicitly configure an external API.
*   **Flexibility:** A powerful "AI Toolkit" allows you to switch between different AI-powered tasks on the fly.
*   **Pluggable Providers:** VibeType is designed to be extensible. You can choose between different AI and Text-to-Speech (TTS) providers to suit your needs, whether you prefer local models for privacy or powerful external APIs for quality.
*   **Customization:** Hotkeys, AI models, and system prompts are all fully customizable to fit your workflow.

## Key Features

VibeType is more than just a dictation tool. It's a suite of voice-powered utilities. For a full list of features and their hotkeys, please see the [**Features Document**](./docs/FEATURES.md).

*   **Standard Dictation:** Quickly transcribe your speech into any text field.
*   **Multi-Provider AI Processing:** Use a local LLM (via Ollama) or a powerful external API (like Cohere) to process your speech for tasks like code generation, rephrasing, or command execution.
*   **Clipboard Processing:** Apply AI transformations (like summarization or correction) to any text on your clipboard using your selected AI provider.
*   **Advanced Multi-Language TTS:** Get audible feedback using the built-in Windows voice, an external API (like OpenAI), or local engines such as **Kokoro TTS**, **Piper**, and the new **ZipVoice voice cloning** pipeline. Highlights include:
    *   **Automatic Language Detection:** Speak in multiple languages and have the TTS engine automatically switch voices.
    *   **Wide Language Support:** High-quality voices for English, Japanese, Spanish, French, Chinese, and more.
  *   **Voice Blending:** Create unique, custom voices by blending existing ones.
  *   **Voice Cloning from Samples:** ZipVoice streams cloned voices using the PyTorch backend with GPU acceleration (optional ONNX support) so you can pick a sample clip in the settings UI and speak with that voice immediately.
*   **Customizable AI Modes:** Switch between different AI "personalities" (like Assistant, Corrector, or Summarizer) instantly.

## MCP Server & GUI

A lightweight local MCP server provides simple HTTP endpoints to enqueue speech for sequential playback (no overlapping).

- Read: [docs/MCP.md](./docs/MCP.md)
- Settings → 🛠️ MCP tab includes:
  - Start/Stop/Restart MCP
  - Live log panel + Clear Logs
  - Ping MCP /health
  - One-click Test Speak (queues a short hello)
  - Auto-start MCP on launch


## Getting Started

1.  Ensure you have a local [Ollama](https://ollama.com/) server running if you wish to use it.
2.  Install the required Python dependencies from `requirements.txt`.
3.  Run `python VibeType.py`.
4.  Configure your hotkeys, AI provider, and TTS provider from the Settings window.

### Enabling Logging

VibeType includes an optional logging helper that streams messages to the console and to a rotating log file. To enable it, import and call `configure_logging()` near the top of your entry point (for example, in `VibeType.main()`):

```python
from core.logging_utils import configure_logging

log_file = configure_logging()
if log_file:
    print(f"Writing logs to {log_file}")
```

By default, logs are written to `%USERPROFILE%\.VibeType\logs\vibetype.log` on Windows (or the equivalent `~/.VibeType/logs/vibetype.log` on macOS/Linux). The helper automatically keeps up to three 5 MB log files, so older logs remain available while preventing unbounded growth.

Tip: the helper returns the log file path so you can surface it in debug UIs or toast notifications.

## Troubleshooting

### Multi-Language TTS Issues

Kokoro TTS relies on a few external dependencies for its powerful multi-language capabilities. If you encounter issues with certain languages, please check the following:

*   **Japanese or Chinese:** If you encounter an error in the logs related to `MeCab`, `fugashi`, or a `RuntimeError` mentioning `unidic` or `mecabrc not found`, the required dictionary was not installed correctly. To fix this, run the following command in your terminal:

    ```sh
    python -m unidic download
    ```

*   **Other Languages (French, Spanish, etc.):** Many other languages are supported via `espeak-ng`. If you have issues with these languages, ensure you have `espeak-ng` installed and accessible in your system's PATH.

---

## Voice Agent Integration (MCP Speak)

- All agent responses must use the MCP speak function for voice feedback, in addition to any text output.
- The MCP speak tool is required for every agent reply, ensuring accessibility and hands-free operation.
- If the MCP or TTS is unavailable, log the failure and continue, but always attempt to speak first.

---


## Startup

.\.venv\Scripts\Activate.ps1



python VibeType.py   