"""Tests for core.hotkey_handler sanitize + action coverage (audit B13)."""
import re
import threading
import time
import unittest
from unittest.mock import patch

import core.hotkey_handler as hh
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


class FakeGlobalHotKeys:
    instances = []

    def __init__(self, hotkeys):
        self.hotkeys = hotkeys
        self.stopped = False
        self._released = threading.Event()
        FakeGlobalHotKeys.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def join(self):
        self._released.wait(timeout=5)

    def stop(self):
        self.stopped = True
        self._released.set()


def _wait_for(predicate, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


class TestRestartListener(unittest.TestCase):
    def setUp(self):
        FakeGlobalHotKeys.instances = []
        self._saved_thread = hh.listener_thread
        self._saved_listener = hh._listener
        hh.listener_thread = None
        hh._listener = None

    def tearDown(self):
        try:
            hh.stop_hotkey_listener()
            thread = hh.listener_thread
            if thread is not None and thread.is_alive():
                thread.join(timeout=2)
        finally:
            hh.listener_thread = self._saved_thread
            hh._listener = self._saved_listener

    def _config(self, hotkey, enabled=True):
        return {"privacy": {"enable_hotkeys": enabled},
                "hotkeys": {"toggle_dictation": [hotkey]}}

    def test_restart_rebinds_with_new_config(self):
        with patch.object(hh.keyboard, "GlobalHotKeys", FakeGlobalHotKeys), \
             patch.object(hh, "load_config", return_value=self._config("<alt>+<caps_lock>")):
            hh.start_hotkey_listener()
            self.assertTrue(_wait_for(lambda: len(FakeGlobalHotKeys.instances) == 1))
            first = FakeGlobalHotKeys.instances[0]
            self.assertIn("<alt>+<caps_lock>", first.hotkeys)

            with patch.object(hh, "load_config", return_value=self._config("<ctrl>+<alt>+d")):
                hh.restart_hotkey_listener()
            self.assertTrue(_wait_for(lambda: len(FakeGlobalHotKeys.instances) == 2))
            second = FakeGlobalHotKeys.instances[1]
            self.assertTrue(first.stopped)
            self.assertIn("<ctrl>+<alt>+d", second.hotkeys)
            self.assertNotIn("<alt>+<caps_lock>", second.hotkeys)

    def test_restart_with_hotkeys_disabled_starts_nothing(self):
        with patch.object(hh.keyboard, "GlobalHotKeys", FakeGlobalHotKeys), \
             patch.object(hh, "load_config", return_value=self._config("<alt>+<caps_lock>")):
            hh.start_hotkey_listener()
            self.assertTrue(_wait_for(lambda: len(FakeGlobalHotKeys.instances) == 1))

            with patch.object(hh, "load_config", return_value=self._config("<alt>+<caps_lock>", enabled=False)):
                hh.restart_hotkey_listener()
            time.sleep(0.3)
            self.assertEqual(len(FakeGlobalHotKeys.instances), 1)
            self.assertTrue(FakeGlobalHotKeys.instances[0].stopped)


if __name__ == "__main__":
    unittest.main()
