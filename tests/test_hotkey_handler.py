"""Tests for core.hotkey_handler sanitize + action coverage (audit B13)."""
import re
import unittest

from core.hotkey_handler import _sanitize_hotkey_string


def _handler_action_keys():
    text = open("core/hotkey_handler.py", encoding="utf-8").read()
    block = re.search(r"action_map = \{(.*?)\n        \}", text, re.S).group(1)
    return set(re.findall(r'"(\w+)":', block))


class TestSanitize(unittest.TestCase):
    def test_spaced_parts(self):
        self.assertEqual(_sanitize_hotkey_string("alt + shift + a"), "<alt>+<shift>+a")

    def test_already_formatted_lowercased(self):
        self.assertEqual(_sanitize_hotkey_string("<Alt>+<Caps_Lock>"), "<alt>+<caps_lock>")

    def test_empty_and_none(self):
        self.assertIsNone(_sanitize_hotkey_string(""))
        self.assertIsNone(_sanitize_hotkey_string(None))

    def test_single_char_unchanged(self):
        self.assertEqual(_sanitize_hotkey_string("x"), "x")


class TestActionCoverage(unittest.TestCase):
    def test_every_default_hotkey_is_bound(self):
        from core.config_manager import load_config
        default_keys = set(load_config().get("hotkeys", {}).keys())
        handler_keys = _handler_action_keys()
        self.assertEqual(default_keys - handler_keys, set(),
                         f"unbound default hotkeys: {sorted(default_keys - handler_keys)}")

    def test_speak_from_clipboard_and_alias_present(self):
        keys = _handler_action_keys()
        self.assertIn("speak_from_clipboard", keys)
        self.assertIn("speak_clipboard", keys)  # back-compat alias

    def test_documented_actions_present(self):
        keys = _handler_action_keys()
        for action in ("summarize_text", "correct_text", "interrupt_speech"):
            self.assertIn(action, keys)


if __name__ == "__main__":
    unittest.main()
