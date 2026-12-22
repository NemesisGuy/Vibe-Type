"""Tests for core.pocket_engine worker protocol (fake subprocess)."""
import io
import json
import os
import queue
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

import core.pocket_engine as pe


class FakeStdout:
    def __init__(self):
        self.lines = queue.Queue()

    def readline(self):
        return self.lines.get(timeout=5)


class FakeStdin:
    def __init__(self, proc):
        self.proc = proc
        self.requests = []

    def write(self, data):
        self.requests.append(data)
        req = json.loads(data)
        # Simulate the worker: write a tiny wav at the requested path, reply ok.
        samples = (np.sin(np.linspace(0, 3, 2400)) * 10000).astype(np.int16)
        with wave.open(req["out"], "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(samples.tobytes())
        self.proc.stdout.lines.put(json.dumps(
            {"id": req["id"], "ok": True, "path": req["out"], "sample_rate": 24000, "seconds": 0.1}))

    def flush(self):
        pass


class FakeProc:
    def __init__(self, cmd, **kwargs):
        self.cmd = cmd
        self.pid = 777
        self.stdout = FakeStdout()
        self.stderr = io.StringIO("")
        self.stdin = FakeStdin(self)
        self.stdout.lines.put(json.dumps({"ready": True, "sample_rate": 24000}))

    def poll(self):
        return None

    def terminate(self):
        pass

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


class TestPocketWorker(unittest.TestCase):
    def test_synthesize_roundtrip(self):
        with patch.object(pe, "pocket_venv_python", return_value="/fake/python.exe"), \
             patch.object(pe.subprocess, "Popen", FakeProc):
            worker = pe.PocketWorker()
            samples, rate = worker.synthesize("hello pocket", "alba", hf_token="hf_test")
            worker.stop()
        self.assertEqual(rate, 24000)
        self.assertEqual(len(samples), 2400)

    def test_worker_error_raises(self):
        class ErrProc(FakeProc):
            def __init__(self, cmd, **kwargs):
                super().__init__(cmd, **kwargs)
                orig_write = self.stdin.write
                def write_and_fail(data):
                    req = json.loads(data)
                    self.stdout.lines.put(json.dumps(
                        {"id": req["id"], "ok": False, "error": "model exploded"}))
                self.stdin.write = write_and_fail

        with patch.object(pe, "pocket_venv_python", return_value="/fake/python.exe"), \
             patch.object(pe.subprocess, "Popen", ErrProc):
            worker = pe.PocketWorker()
            with self.assertRaises(RuntimeError):
                worker.synthesize("boom", "alba")
            worker.stop()

    def test_missing_venv_raises_clear_error(self):
        with patch.object(pe, "pocket_venv_python", return_value=None):
            worker = pe.PocketWorker()
            with self.assertRaises(FileNotFoundError):
                worker.synthesize("hi", "alba")


class TestPocketConfigDefaults(unittest.TestCase):
    def test_pocket_defaults_present(self):
        # Isolate from the live user config (whose voice legitimately differs
        # once a user picks a custom voice): point load_config at a missing
        # file so it returns the factory defaults.
        import os
        import core.config_manager as cm
        missing = os.path.join(tempfile.gettempdir(), "vibetype-no-such-config.json")
        with patch.object(cm, "get_config_path", return_value=missing), \
             patch.object(cm, "get_default_input_device_index", return_value=0):
            cfg = cm.load_config()
        self.assertIn("Pocket TTS", cfg.get("tts_providers", {}))
        self.assertEqual(cfg["tts_providers"]["Pocket TTS"]["voice"], "alba")


if __name__ == "__main__":
    unittest.main()
