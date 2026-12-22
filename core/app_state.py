# core/app_state.py

import os
import time
import threading
import re
import logging
from collections import deque

logger = logging.getLogger(__name__)

import pyautogui

# Import from core
import core.audio_capture
import core.audio_enhance
import core.transcription
import core.text_injection
import core.clipboard_manager
import core.transcript_saver
import core.tts
import core.ai
from core.config_manager import load_config, save_config
from core.analytics import increment_usage
from MCP.manager import MCPManager

# --- MCP Manager (module-level wrappers for GUI) ---
_mcp_manager = MCPManager()
_mcp_log_callback = None
_mcp_log_history = deque(maxlen=100)  # Store the last 100 log lines

try:
    _mcp_auto_start = load_config().get('mcp', {}).get('auto_start', False)
except Exception:
    _mcp_auto_start = False

def _mcp_log_wrapper(line):
    """Internal wrapper to store and forward MCP logs."""
    _mcp_log_history.append(line)
    if _mcp_log_callback:
        _mcp_log_callback(line)

# Always set the internal wrapper as the callback
_mcp_manager.set_log_callback(_mcp_log_wrapper)

def register_mcp_log_callback(callback):
    """Registers a GUI callback to receive MCP log lines."""
    global _mcp_log_callback
    _mcp_log_callback = callback

def get_mcp_log_history():
    """Returns the recent history of MCP logs."""
    return list(_mcp_log_history)

def clear_mcp_log_history():
    """Clears the MCP log history buffer."""
    _mcp_log_history.clear()

def start_mcp():
    """Start the MCP server if not running."""
    _mcp_manager.start()

def stop_mcp():
    """Stop the MCP server if running."""
    _mcp_manager.stop()

def restart_mcp():
    """Restart the MCP server."""
    _mcp_manager.restart()

def is_mcp_running() -> bool:
    """Return True if MCP server subprocess is running."""
    return _mcp_manager.is_running()

def set_mcp_auto_start(value: bool):
    """Persist and apply the MCP auto-start preference."""
    global _mcp_auto_start
    _mcp_auto_start = bool(value)
    cfg = load_config()
    if 'mcp' not in cfg:
        cfg['mcp'] = {}
    cfg['mcp']['auto_start'] = _mcp_auto_start
    save_config(cfg)

def maybe_auto_start_mcp():
    """Auto-start MCP on app launch if enabled in config."""
    if _mcp_auto_start and not is_mcp_running():
        logger.info("Auto-starting MCP server...")
        start_mcp()

# Attempt auto-start on module import
try:
    maybe_auto_start_mcp()
except Exception as _e:
    logger.error(f"Failed to auto-start MCP server: {_e}")

# --- State & Command Queue ---
is_recording = False
is_ai_dictation_session = False
command_queue = None  # The GUI will set this queue.
status_callback = None # For tray icon updates

print("--- core/app_state.py: LATEST STABLE VERSION IS RUNNING ---") # DIAGNOSTIC

def _strip_markdown_for_speech(text: str) -> str:
    text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    text = re.sub(r'\*(.*?)\*', r'\1', text)
    text = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', text)
    text = re.sub(r'#+\s', '', text)
    text = re.sub(r'-\s', '', text)
    text = re.sub(r'>\s', '', text)
    return text

def _strip_logs_for_speech(text: str) -> str:
    """Remove log/diagnostic lines and token dumps so TTS doesn't read them."""
    if not text:
        return text
    lines = text.splitlines()
    keep: list[str] = []
    log_prefix = re.compile(r'^\s*(INFO|DEBUG|WARNING|ERROR|TRACEBACK|EXCEPTION|Status update:|Copied to clipboard:)', re.IGNORECASE)
    for line in lines:
        if log_prefix.match(line):
            continue
        if 'kokoro_tts.' in line or 'G2P output for text' in line or 'MToken(' in line:
            continue
        keep.append(line)
    cleaned = '\n'.join(keep)
    # Remove inline token dumps like MToken(...) and parentheses blocks that look like dumps
    cleaned = re.sub(r'MToken\([^)]*\)', '', cleaned)
    cleaned = re.sub(r'\(lang: [^)]+\)', '', cleaned)
    # Collapse repeated whitespace
    cleaned = re.sub(r'[ \t]{2,}', ' ', cleaned)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    return cleaned.strip()

def _update_status(status: str):
    logger.info(f"Status update: {status}")
    if status_callback:
        status_callback(f"VibeType - {status}")

def _submit_to_ai(text: str, mode: str):
    """Helper function to handle the common logic of sending text to the AI and processing the response."""
    config = load_config()
    _update_status("AI Processing")
    active_provider = config.get('active_ai_provider', 'Unknown')
    increment_usage("ai_provider_usage", active_provider)
    increment_usage("ai_mode_usage", mode)

    # Check if we should use thinking fillers and if TTS is enabled
    use_fillers = config.get('ai_providers', {}).get('Ollama', {}).get('use_thinking_fillers', False)  # Default to False
    speak_response = config.get('ai_providers', {}).get('Ollama', {}).get('speak_response', True)
    active_tts_provider = config.get('active_tts_provider', 'Unknown')
    tts_enabled = config.get('tts_providers', {}).get(active_tts_provider, {}).get('enabled', False)

    # Set up TTS callback for thinking fillers if both are enabled
    tts_callback = None
    if use_fillers and speak_response and tts_enabled:
        def tts_callback_func(voice, text, language, speed):
            """Callback to speak filler phrases during AI thinking"""
            try:
                import core.tts
                # Use a shorter text preparation for fillers to avoid delays
                clean_text = text.strip()
                # Only speak if the text is reasonable length to avoid queue buildup
                if len(clean_text) < 100:
                    core.tts.speak_text(clean_text)
            except Exception as e:
                logger.error(f"Error speaking filler phrase: {e}")

        tts_callback = tts_callback_func

    # Call AI with filler support
    try:
        final_text = core.ai.get_ai_response(text, mode=mode, use_fillers=use_fillers, tts_callback=tts_callback)
    except Exception as e:
        # Ensure fillers are stopped if AI call fails
        if use_fillers:
            try:
                from core.thinking_fillers import thinking_fillers
                thinking_fillers.stop_thinking_mode()
            except Exception:
                pass
        raise e

    logger.info(f"Final text after AI processing: {final_text}")

    if config.get('enable_text_injection', True):
        core.text_injection.inject_text(final_text)

    core.clipboard_manager.copy_to_clipboard(final_text)
    core.transcript_saver.save_transcript(f"Original: {text}\nAI: {final_text}")

    # Use the 'speak_response' setting from the Ollama provider config
    if speak_response and tts_enabled:
        _update_status("Speaking")
        increment_usage("tts_engine_usage", active_tts_provider)
        text_for_speech = _strip_markdown_for_speech(final_text)
        core.tts.speak_text(text_for_speech)

_processing_lock = threading.Lock()

def _processing_task(is_ai_task: bool, mode_override: str = None, audio_path: str = "temp_recording.wav"):
    # Serialize sessions: enhance/transcribe/inject of one dictation must
    # never interleave with the next, even though recordings are now
    # per-session files.
    with _processing_lock:
        _processing_task_locked(is_ai_task, mode_override, audio_path)

def _cleanup_session_audio(audio_path):
    """Remove a session's recording (and its enhanced sibling) after use."""
    candidates = {audio_path}
    if audio_path:
        base, _ext = os.path.splitext(audio_path)
        candidates.add(base + "_enhanced.wav")
    for path in candidates:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

def _processing_task_locked(is_ai_task: bool, mode_override: str = None, audio_path: str = "temp_recording.wav"):
    original_audio_path = audio_path
    _proc_t0 = time.perf_counter()
    _stage_t0 = _proc_t0
    try:
        _update_status("Transcribing")
        original_audio_path = audio_path
        if load_config().get('audio', {}).get('enhance_enabled'):
            enhanced_path = core.audio_enhance.enhance_audio_file(audio_path)
            logger.info(f"Enhance stage took {time.perf_counter() - _stage_t0:.2f}s")
            if enhanced_path:
                audio_path = enhanced_path
            else:
                _update_status("Transcribing (cleanup unavailable)")
        _stage_t0 = time.perf_counter()
        try:
            transcribed_text = core.transcription.transcribe_audio(audio_path)
            logger.info(f"Transcription stage took {time.perf_counter() - _stage_t0:.2f}s")
        except core.transcription.TranscriptionError as e:
            logger.error(f"Transcription failed: {e}")
            return
        logger.info(f"Transcription result: {transcribed_text}")

        if not transcribed_text:
            logger.info("Transcription produced no speech (empty result).")
            return

        config = load_config()
        final_text = transcribed_text

        if is_ai_task:
            mode = mode_override if mode_override else config.get('active_prompt', 'Chat')
            _submit_to_ai(transcribed_text, mode)
        else:
            # Standard dictation: just inject/copy/save/speak the transcript
            if config.get('enable_text_injection', True):
                core.text_injection.inject_text(final_text)
            
            core.clipboard_manager.copy_to_clipboard(final_text)
            core.transcript_saver.save_transcript(f"Original: {transcribed_text}")

            if config.get('audio', {}).get('speak_transcription_result', True):
                active_tts_provider = config.get('active_tts_provider', 'Unknown')
                if config.get('tts_providers', {}).get(active_tts_provider, {}).get('enabled'):
                    _update_status("Speaking")
                    increment_usage("tts_engine_usage", active_tts_provider)
                    text_for_speech = _strip_markdown_for_speech(final_text)
                    logger.info(
                        f"Processing (enhance+transcribe) took {time.perf_counter() - _proc_t0:.2f}s; "
                        f"queueing speech via {active_tts_provider}"
                    )
                    core.tts.speak_text(text_for_speech)
    finally:
        _cleanup_session_audio(original_audio_path)
        _update_status("Idle")
        logger.info("Processing thread finished.")

def _read_smart_task():
    """Saves clipboard, copies selected text, speaks it. If no text is selected, it speaks the original clipboard content."""
    import time
    original_clipboard = core.clipboard_manager.get_clipboard_content()
    try:
        core.clipboard_manager.copy_to_clipboard('') # Clear clipboard to ensure we get the new selection
        pyautogui.hotkey('ctrl', 'c')
        # Wait for clipboard to update, up to 0.5s
        selected_text = None
        for _ in range(10):
            time.sleep(0.05)
            selected_text = core.clipboard_manager.get_clipboard_content()
            if selected_text and selected_text != original_clipboard:
                break
        # Log raw clipboard content
        logger.info(f"[TTS] Raw selected_text: '{selected_text[:100] if selected_text else 'None'}{'...' if selected_text and len(selected_text) > 100 else ''}'")
        text_to_speak = None
        source = ""
        if selected_text and selected_text.strip():
            text_to_speak = selected_text
            source = "selected text"
        elif original_clipboard and original_clipboard.strip():
            text_to_speak = original_clipboard
            source = "clipboard"
        # Sanitize selection before speaking
        if text_to_speak:
            config = load_config()
            active_tts_provider = config.get('active_tts_provider', 'Unknown')
            increment_usage("tts_engine_usage", active_tts_provider)
            sanitized = _strip_logs_for_speech(text_to_speak)
            sanitized = _strip_markdown_for_speech(sanitized)
            logger.info(f"[TTS] Sanitized text: '{sanitized[:100] if sanitized else 'None'}{'...' if sanitized and len(sanitized) > 100 else ''}'")

            # Check for very long text that might cause memory issues
            if len(sanitized) > 5000:
                logger.info(f"[TTS] Warning: Very long text ({len(sanitized)} chars), truncating to prevent memory issues")
                sanitized = sanitized[:5000] + "... (text truncated for performance)"

            if not sanitized.strip():
                core.tts.speak_text("No text selected.")
                logger.info("[TTS] No text selected after sanitization.")
            else:
                logger.info(f"Reading from {source}: '{sanitized[:50]}{'...' if len(sanitized) > 50 else ''}'")
                _update_status("Speaking")

                # Add error handling for TTS to prevent crashes
                try:
                    core.tts.speak_text(sanitized)
                except Exception as e:
                    logger.error(f"[TTS] Error during speech synthesis: {e}")
                    core.tts.speak_text("Error occurred during text to speech processing.")
        else:
            core.tts.speak_text("No text selected.")
            logger.info("[TTS] No text selected or clipboard is empty.")
        time.sleep(1) # Give a moment for speech to start
    except Exception as e:
        logger.error(f"ERROR in _read_smart_task: {e}")
        try:
            core.tts.speak_text("Error reading text.")
        except Exception:
            pass  # Avoid cascading errors
    finally:
        if original_clipboard is not None:
            try:
                core.clipboard_manager.copy_to_clipboard(original_clipboard)
            except Exception as e:
                logger.error(f"Error restoring clipboard: {e}")
        _update_status("Idle")

def _process_text_from_selection_or_clipboard_task(mode_override: str = None):
    """Task to get text from selection or clipboard and process it with AI."""
    try:
        # 1. Get text to process
        original_clipboard = core.clipboard_manager.get_clipboard_content()
        core.clipboard_manager.copy_to_clipboard('')
        pyautogui.hotkey('ctrl', 'c')
        time.sleep(0.1)
        text_to_process = core.clipboard_manager.get_clipboard_content()
        source = "selected text"

        # Fallback to clipboard if no text was selected
        if not text_to_process and original_clipboard:
            text_to_process = original_clipboard
            source = "clipboard"
        
        # Restore clipboard
        if original_clipboard is not None:
            core.clipboard_manager.copy_to_clipboard(original_clipboard)

        if not text_to_process:
            logger.info("No text selected or in clipboard. Nothing to process.")
            _update_status("Idle")
            return

        # 2. Process it
        logger.info(f"Processing {source} with AI...")
        config = load_config()
        mode = mode_override if mode_override else config.get('active_prompt', 'Chat')
        _submit_to_ai(text_to_process, mode)
        
        _update_status("Idle")
    except Exception as e:
        logger.error(f"Error in _process_text_from_selection_or_clipboard_task: {e}")
        _update_status("Idle")

# --- Public Functions ---
def toggle_dictation(is_ai_dictation: bool = False, mode_override: str = None):
    global is_recording, is_ai_dictation_session
    increment_usage("hotkey_usage", "toggle_dictation")
    if not is_recording:
        # Privacy gate: microphone access toggle must actually gate recording.
        if not load_config().get('privacy', {}).get('enable_microphone', True):
            logger.info("Dictation ignored: microphone access is disabled in Privacy settings.")
            return
        logger.info("Starting dictation...")
        is_ai_dictation_session = is_ai_dictation
        is_recording = True
        started_path = core.audio_capture.start_capture()
        if started_path is None:
            is_recording = False
            logger.info("Dictation did not start (recorder busy or unavailable).")
            return
        _update_status("Listening")
    else:
        logger.info("Stopping dictation...")
        is_recording = False
        audio_path = core.audio_capture.stop_capture()
        if not audio_path:
            logger.info("No usable recording captured; nothing to transcribe.")
            _update_status("Idle")
            return
        # Timestamp the stop so TTS can log hotkey-stop -> first-audio latency.
        try:
            core.tts.note_dictation_stopped()
        except Exception:
            pass
        processing_thread = threading.Thread(
            target=_processing_task, args=(is_ai_dictation_session, mode_override, audio_path), daemon=True
        )
        processing_thread.start()

def speak_from_clipboard():
    increment_usage("hotkey_usage", "speak_from_clipboard")
    threading.Thread(target=_read_smart_task, daemon=True).start()

def process_clipboard_with_ai():
    """Processes selected text or clipboard content with the user's active AI prompt."""
    increment_usage("hotkey_usage", "process_clipboard_with_ai")
    threading.Thread(target=_process_text_from_selection_or_clipboard_task, args=(None,), daemon=True).start()

def explain_selected_text():
    """Processes selected text or clipboard content with the 'Explain' AI prompt."""
    increment_usage("hotkey_usage", "explain_selected_text")
    threading.Thread(target=_process_text_from_selection_or_clipboard_task, args=("Explain",), daemon=True).start()

def summarize_text():
    """Processes selected text or clipboard content with the 'Summarize' AI prompt."""
    increment_usage("hotkey_usage", "summarize_text")
    threading.Thread(target=_process_text_from_selection_or_clipboard_task, args=("Summarize",), daemon=True).start()

def correct_text():
    """Processes selected text or clipboard content with the 'Correct' AI prompt."""
    increment_usage("hotkey_usage", "correct_text")
    threading.Thread(target=_process_text_from_selection_or_clipboard_task, args=("Correct",), daemon=True).start()

def read_selected_text():
    increment_usage("hotkey_usage", "read_selected_text")
    threading.Thread(target=_read_smart_task, daemon=True).start()

def start_voice_conversation():
    """Starts a voice conversation using the 'Chat' AI prompt."""
    increment_usage("hotkey_usage", "start_voice_conversation")
    toggle_dictation(is_ai_dictation=True, mode_override="Chat")

def interrupt_speech():
    """Interrupts any ongoing or queued speech."""
    increment_usage("hotkey_usage", "interrupt_speech")
    core.tts.stop_speech()

def register_command_queue(q):
    global command_queue
    command_queue = q

def register_status_callback(callback):
    """Registers a callback function to receive status updates."""
    global status_callback
    status_callback = callback
