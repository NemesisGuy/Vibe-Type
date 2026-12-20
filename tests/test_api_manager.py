"""Tests for core.api_manager lifecycle (unified owner, port preflight)."""
import unittest
from unittest.mock import MagicMock, patch

import core.api_manager as am


class FakePopen:
    def __init__(self, cmd, **kwargs):
        self.cmd = cmd
        self.pid = 424242
        self.kwargs = kwargs
        self.stdout = None
        self.stderr = None

    def poll(self):
        return None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class FakeSocket:
    connect_result = 111  # refused = port free

    def __init__(self, *a, **k):
        pass

    def settimeout(self, t):
        pass

    def connect_ex(self, addr):
        return type(self).connect_result

    def close(self):
        pass


class TestApiManager(unittest.TestCase):
    def setUp(self):
        am.api_process = None
        self.addCleanup(lambda: setattr(am, "api_process", None))

    def _cfg(self, **kw):
        base = {"api": {"enabled": True, "host": "127.0.0.1", "port": 9031, "token": ""}}
        base["api"].update(kw)
        return base

    def test_start_spawns_subprocess_with_env(self):
        with patch.object(am, "load_config", return_value=self._cfg(token="sekret")), \
             patch("socket.socket", FakeSocket), \
             patch.object(am.subprocess, "Popen", side_effect=FakePopen) as popen:
            proc = am.start_api_server()
        self.assertIsNotNone(proc)
        cmd = popen.call_args[0][0]
        self.assertIn("--vibetype-api", cmd) if getattr(am.sys, "frozen", False) else self.assertTrue(cmd[1].endswith("api.py"))
        env = popen.call_args[1]["env"]
        self.assertEqual(env["VIBETYPE_API_HOST"], "127.0.0.1")
        self.assertEqual(env["VIBETYPE_API_PORT"], "9031")
        self.assertEqual(env["VIBETYPE_API_TOKEN"], "sekret")

    def test_start_refuses_when_port_busy(self):
        class BusySocket(FakeSocket):
            connect_result = 0
        with patch.object(am, "load_config", return_value=self._cfg()), \
             patch("socket.socket", BusySocket), \
             patch.object(am.subprocess, "Popen", side_effect=FakePopen) as popen:
            self.assertIsNone(am.start_api_server())
            popen.assert_not_called()

    def test_start_skips_when_disabled(self):
        with patch.object(am, "load_config", return_value=self._cfg(enabled=False)):
            self.assertIsNone(am.start_api_server())

    def test_stop_tree_kills_popen(self):
        fake = FakePopen(["x"])
        am.api_process = fake
        with patch.object(am.subprocess, "run") as run:
            am.stop_api_server()
        self.assertIsNone(am.api_process)
        args = run.call_args[0][0]
        self.assertEqual(args[0], "taskkill")
        self.assertIn("424242", args)

    def test_start_noop_when_already_running(self):
        am.api_process = FakePopen(["x"])
        with patch.object(am, "load_config", return_value=self._cfg()):
            self.assertIs(am.start_api_server(), am.api_process)


if __name__ == "__main__":
    unittest.main()
