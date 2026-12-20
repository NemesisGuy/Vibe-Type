# core/text_injection.py

from pynput.keyboard import Controller, Key
import pyperclip
import time


def _clipboard_privacy_on():
    try:
        from core.config_manager import load_config
        return bool(load_config().get('privacy', {}).get('clipboard_privacy', False))
    except Exception:
        return False


def inject_text(text: str):
    """
    Injects text at the cursor using pynput.

    Normal path: clipboard + synthetic Ctrl+V (fast, handles Unicode).
    Privacy path (clipboard_privacy on): types characters directly with
    pynput so the text never touches the system clipboard; falls back to
    the clipboard path for characters the keyboard layout cannot type.
    """
    if not text:
        print("No text to inject.")
        return

    keyboard = Controller()

    if _clipboard_privacy_on():
        try:
            print("Injecting text via keystrokes (clipboard privacy on)...")
            keyboard.type(text)
            return
        except Exception as e:
            print(f"Keystroke injection failed ({e}); falling back to clipboard paste.")

    print(f"Injecting text via pynput and clipboard: '{text}'")
    original_clipboard = None
    copied = False
    try:
        # Save the current clipboard content
        original_clipboard = pyperclip.paste()

        # Copy the new text to the clipboard
        pyperclip.copy(text)
        copied = True

        # Give the clipboard a moment to update
        time.sleep(0.1)

        # Use pynput to simulate a paste command (Ctrl+V)
        print("Sending paste command via pynput...")
        with keyboard.pressed(Key.ctrl):
            keyboard.press('v')
            keyboard.release('v')
        print("Paste command sent.")

        # Restore the original clipboard content after a short delay
        time.sleep(0.5)
    except Exception as e:
        print(f"An error occurred during pynput text injection: {e}")
        print("This could be a permissions issue with pynput.")
    finally:
        if copied and original_clipboard is not None:
            try:
                pyperclip.copy(original_clipboard)
                print("Original clipboard content restored.")
            except Exception:
                pass
