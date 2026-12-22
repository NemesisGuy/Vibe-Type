# core/hotkey_handler.py

from pynput import keyboard
import threading
import logging

logger = logging.getLogger(__name__)

# Import from core
from core.config_manager import load_config
from core.app_state import (
    toggle_dictation,
    speak_from_clipboard,
    process_clipboard_with_ai,
    explain_selected_text,
    summarize_text,
    correct_text,
    read_selected_text,
    start_voice_conversation,
    interrupt_speech
)

listener_thread = None
_listener = None

def _sanitize_hotkey_string(hotkey_string: str) -> str:
    """
    Converts a user-friendly hotkey string into the format required by pynput.
    Example: "alt + shift + a" -> "<alt>+<shift>+a"
    """
    if not hotkey_string:
        return None
    # If it already seems to be in the correct format, just return it
    if '<' in hotkey_string and '>' in hotkey_string:
        return hotkey_string.lower()
    
    # Otherwise, parse and format it
    sanitized_parts = []
    parts = hotkey_string.split('+')
    for part in parts:
        part = part.strip().lower()
        if len(part) > 1:
            sanitized_parts.append(f"<{part}>")
        else:
            sanitized_parts.append(part)
            
    return '+'.join(sanitized_parts)

def _start_listener():
    """Initializes the pynput listener with all configured hotkeys from the config file."""
    try:
        config = load_config()

        if not config.get('privacy', {}).get('enable_hotkeys', True):
            logger.info("Hotkey listener not started: Enable Global Hotkeys is off in Privacy settings.")
            return

        action_map = {
            "toggle_dictation": lambda: toggle_dictation(is_ai_dictation=False),
            "ai_dictation": lambda: toggle_dictation(is_ai_dictation=True),
            "speak_from_clipboard": speak_from_clipboard,
            # Back-compat alias: older configs used this key name.
            "speak_clipboard": speak_from_clipboard,
            "process_clipboard": process_clipboard_with_ai,
            "explain_text": explain_selected_text,
            "summarize_text": summarize_text,
            "correct_text": correct_text,
            "read_text": read_selected_text,
            "voice_conversation": start_voice_conversation,
            "interrupt_speech": interrupt_speech,
        }

        hotkeys_to_listen = {}
        configured_hotkeys = config.get('hotkeys', {})

        for action_name, action_func in action_map.items():
            hotkey_list = configured_hotkeys.get(action_name, [])
            for hotkey_string in hotkey_list:
                sanitized_hotkey = _sanitize_hotkey_string(hotkey_string)
                if sanitized_hotkey:
                    if sanitized_hotkey in hotkeys_to_listen:
                        logger.warning(f"Duplicate hotkey '{sanitized_hotkey}' detected. It will only be mapped to the first action found.")
                    else:
                        hotkeys_to_listen[sanitized_hotkey] = action_func

        if not hotkeys_to_listen:
            logger.warning("No hotkeys configured. Listener will not start.")
            return

        logger.info(f"Attempting to start GlobalHotKeys listener for: {list(hotkeys_to_listen.keys())}")

        global _listener
        with keyboard.GlobalHotKeys(hotkeys_to_listen) as h:
            _listener = h
            try:
                h.join()
            finally:
                if _listener is h:
                    _listener = None

    except Exception:
        logger.exception("FATAL ERROR in hotkey listener thread")

def start_hotkey_listener():
    """Starts the global hotkey listener in a separate daemon thread."""
    global listener_thread
    if listener_thread is None or not listener_thread.is_alive():
        logger.info("Starting hotkey listener thread...")
        listener_thread = threading.Thread(target=_start_listener, daemon=True)
        listener_thread.start()
    else:
        logger.info("Hotkey listener already running.")

def stop_hotkey_listener():
    """Stops the running listener (if any) so settings can re-apply live."""
    listener = _listener
    if listener is not None:
        try:
            listener.stop()
        except Exception:
            logger.exception("Error stopping hotkey listener")

def restart_hotkey_listener():
    """Restart the listener with current config (hotkey bindings / enable toggle).

    Called on Settings save so binding changes apply immediately instead of
    requiring an app restart.
    """
    stop_hotkey_listener()
    thread = listener_thread
    if thread is not None and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=3)
    start_hotkey_listener()
