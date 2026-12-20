# core/api_manager.py
"""Single owner for the REST API server subprocess lifecycle.

Historically there were two competing mechanisms (a Popen in VibeType.py for
auto-start and a multiprocessing.Process here for the Settings buttons), which
meant Settings > Stop didn't stop the auto-started server. Everything now
goes through this module: one subprocess (`api/api.py`), tracked in
`api_process`, stopped by tree-kill so the venv launcher's real interpreter
child dies too.
"""
import os
import subprocess
import sys
import time

import requests

from core.config_manager import load_config
from core.utils import get_resource_path

# --- Globals for managing the server process ---
api_process = None  # subprocess.Popen handle (or legacy multiprocessing.Process)


def _is_alive(proc):
    if proc is None:
        return False
    if hasattr(proc, "poll"):  # Popen
        return proc.poll() is None
    return proc.is_alive()  # multiprocessing.Process


def _kill_tree(pid):
    if not pid:
        return
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, timeout=10)
    except Exception:
        pass


def start_api_server():
    """Starts the API server subprocess (api/api.py), honoring config host/port/token."""
    global api_process
    if _is_alive(api_process):
        print("API server is already running.")
        return api_process

    config = load_config()
    api_config = config.get('api', {})
    if not api_config.get('enabled', True):
        print("API server is disabled in settings; not starting.")
        return None

    host = api_config.get('host', '127.0.0.1')
    port = int(api_config.get('port', 9031))
    # Port pre-flight: avoid spawning a duplicate that dies on bind.
    import socket
    _probe_host = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    _sock = socket.socket()
    _sock.settimeout(0.5)
    try:
        if _sock.connect_ex((_probe_host, port)) == 0:
            print(f"API port {port} is already in use (existing server?); not starting another.")
            return None
    except OSError:
        pass
    finally:
        _sock.close()
    project_root = get_resource_path(".")
    api_path = get_resource_path(os.path.join("api", "api.py"))

    env = os.environ.copy()
    env['PYTHONPATH'] = project_root + os.pathsep + env.get('PYTHONPATH', '')
    env['PYTHONUNBUFFERED'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'
    env['VIBETYPE_API_HOST'] = host
    env['VIBETYPE_API_PORT'] = str(port)
    token = api_config.get('token', '')
    if token:
        env['VIBETYPE_API_TOKEN'] = token

    # Frozen (PyInstaller): sys.executable is the app exe itself; use the
    # internal --vibetype-api entry point instead of the script path.
    if getattr(sys, 'frozen', False):
        api_cmd = [sys.executable, '--vibetype-api']
    else:
        api_cmd = [sys.executable, api_path]
    api_process = subprocess.Popen(
        api_cmd,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, cwd=project_root, env=env, bufsize=1,
    )
    try:
        from core.process_job import assign_child_to_job
        assign_child_to_job(api_process)
    except Exception:
        pass
    print(f"API server started with PID {api_process.pid} on {host}:{port}")
    return api_process


def stop_api_server():
    """Stops the API server process (both Popen-subprocess and legacy handles)."""
    global api_process
    if not _is_alive(api_process):
        print("API server is not running.")
        api_process = None
        return
    pid = getattr(api_process, "pid", None)
    print(f"Stopping API server with PID {pid}...")
    if hasattr(api_process, "poll"):  # Popen: tree-kill so venv-launcher children die too
        _kill_tree(pid)
        try:
            api_process.wait(timeout=5)
        except Exception:
            try:
                api_process.kill()
            except Exception:
                pass
    else:  # legacy multiprocessing.Process
        api_process.terminate()
        api_process.join(timeout=5)
        if api_process.is_alive():
            print("Process did not terminate gracefully, killing.")
            api_process.kill()
    api_process = None
    print("API server stopped.")


def restart_api_server():
    """Restarts the API server."""
    stop_api_server()
    time.sleep(1)  # Give the OS a moment to release the port
    start_api_server()


def is_api_running():
    """Checks if the API server is running and responsive."""
    config = load_config()
    api_config = config.get('api', {})
    port = api_config.get('port', 9031)
    host = api_config.get('host', '127.0.0.1')
    probe_host = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    if _is_alive(api_process):
        try:
            resp = requests.get(f"http://{probe_host}:{port}/api/v1/status", timeout=1)
            return "running" if resp.status_code == 200 else "error"
        except Exception:
            return "error"
    # Try to ping anyway (in case started externally)
    try:
        resp = requests.get(f"http://{probe_host}:{port}/api/v1/status", timeout=1)
        return "running" if resp.status_code == 200 else "stopped"
    except Exception:
        return "stopped"
