# core/pocket_engine.py
"""Parent-side Pocket TTS worker client (runs in the main VibeType process).

Pocket TTS (pocket-tts by Kyutai) needs a newer torch than the main venv
pins, so — like ZipVoice — it runs in its own venv (`.venv_pocket`), but as
a *persistent worker*: the model loads once and stays warm, so repeat
synthesis is ~0.6x realtime on CPU instead of a cold subprocess per call.
Weights are gated on Hugging Face (kyutai/pocket-tts, CC-BY-4.0): the
worker's first load downloads them via huggingface_hub using HF_TOKEN from
the Pocket TTS config (encrypted at rest in config.json).
"""
import json
import os
import subprocess
import sys
import threading
import time
import wave

import numpy as np

from core.utils import get_resource_path

POCKET_VENV_NAME = ".venv_pocket"


def pocket_venv_python():
    path = get_resource_path(os.path.join(POCKET_VENV_NAME, "Scripts", "python.exe"))
    return path if os.path.exists(path) else None


def pocket_environment_ready():
    return pocket_venv_python() is not None


def ensure_pocket_environment(progress_cb=None):
    """Create .venv_pocket and install pocket-tts (one-time, ~minutes).

    Returns the venv python path. Raises RuntimeError on failure.
    progress_cb(message:str) receives coarse progress lines.
    """
    root = get_resource_path(".")
    venv_dir = os.path.join(root, POCKET_VENV_NAME)
    python_exe = os.path.join(venv_dir, "Scripts", "python.exe")
    if os.path.exists(python_exe):
        return python_exe
    if progress_cb:
        progress_cb("Creating Pocket TTS environment (.venv_pocket)...")
    subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True, timeout=300)
    if progress_cb:
        progress_cb("Installing pocket-tts (includes torch; this takes a few minutes)...")
    # NOTE: do not `--upgrade pip` in the same command — newer pip's resolver
    # rejects this install (observed conflict during first-run bootstrap).
    result = subprocess.run(
        [python_exe, "-m", "pip", "install", "pocket-tts==1.1.1"],
        capture_output=True, text=True, timeout=1800,
    )
    if result.returncode != 0:
        raise RuntimeError(f"pocket-tts install failed: {(result.stderr or result.stdout)[-500:]}")
    if progress_cb:
        progress_cb("Pocket TTS environment ready.")
    return python_exe


class PocketWorker:
    """Owns one persistent pocket_worker subprocess over JSON-lines pipes."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._next_id = 1
        self.sample_rate = 24000

    def _start(self, hf_token=""):
        python_exe = pocket_venv_python()
        if python_exe is None:
            raise FileNotFoundError(
                "Pocket TTS environment not installed (.venv_pocket missing). "
                "Install it from Settings → Pocket TTS."
            )
        worker_script = get_resource_path(os.path.join("core", "pocket_worker.py"))
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        if hf_token:
            env["HF_TOKEN"] = hf_token
        self._proc = subprocess.Popen(
            [python_exe, worker_script],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            cwd=get_resource_path("."), env=env,
        )
        # The worker stderr is inherited via PIPE but unread; keep it drained
        # to avoid pipe-buffer deadlock on verbose warnings.
        threading.Thread(target=self._drain_stderr, daemon=True).start()
        ready_line = self._proc.stdout.readline()
        if not ready_line:
            tail = " | ".join(list(getattr(self, "_stderr_tail", []))[-3:])
            raise RuntimeError(f"Pocket worker exited during startup. Last worker output: {tail[:400]}")
        ready = json.loads(ready_line)
        if not ready.get("ready"):
            raise RuntimeError(f"Pocket worker did not become ready: {ready_line.strip()[:300]}")
        self.sample_rate = int(ready.get("sample_rate", 24000))

    def _drain_stderr(self):
        # Keep the last lines so startup/synth failures are diagnosable
        # instead of vanishing into a drained pipe (this hid the gated-
        # download 401 that made the Pocket test button appear dead).
        from collections import deque
        self._stderr_tail = deque(maxlen=20)
        try:
            for _line in self._proc.stderr:
                self._stderr_tail.append(_line.rstrip())
        except Exception:
            pass

    def synthesize(self, text, voice, hf_token="", timeout=300):
        """Synthesize text with `voice` (builtin name or .safetensors/.wav path).

        Returns (samples_float32, sample_rate). Raises on worker failure.
        """
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self._start(hf_token)
            request_id = self._next_id
            self._next_id += 1
            import tempfile
            fd, out_path = tempfile.mkstemp(suffix=".wav", prefix="pocket_")
            os.close(fd)
            request = {"id": request_id, "text": text, "voice": voice, "out": out_path}
            try:
                self._proc.stdin.write(json.dumps(request) + "\n")
                self._proc.stdin.flush()
                # Blocking readline with timeout via thread join pattern:
                # pipes don't support timeouts natively, so read in a helper
                # thread and join with the request timeout.
                result_box = {}

                def _read():
                    try:
                        result_box["line"] = self._proc.stdout.readline()
                    except Exception as e:  # noqa: BLE001
                        result_box["error"] = e

                reader = threading.Thread(target=_read, daemon=True)
                reader.start()
                reader.join(timeout=timeout)
                if reader.is_alive():
                    self.stop()
                    raise TimeoutError(f"Pocket TTS synthesis timed out after {timeout}s")
                if "error" in result_box:
                    raise result_box["error"]
                response = json.loads(result_box.get("line") or "{}")
                if not response.get("ok"):
                    raise RuntimeError(f"Pocket worker error: {response.get('error', 'unknown')}")
                with wave.open(response["path"], "rb") as wf:
                    sample_rate = wf.getframerate()
                    frames = wf.readframes(wf.getnframes())
                samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
                return samples, sample_rate
            finally:
                if os.path.exists(out_path):
                    try:
                        os.remove(out_path)
                    except OSError:
                        pass

    def stop(self):
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass


_worker = None
_worker_lock = threading.Lock()


def get_pocket_worker():
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = PocketWorker()
        return _worker
