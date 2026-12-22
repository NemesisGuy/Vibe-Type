# vibe_type.py

# Frozen-child dispatch MUST run before the heavy gui/core imports below:
# in PyInstaller builds sys.executable is this EXE, and api_manager/MCP
# spawn it with internal flags. Importing the full app chain first would
# drag the tray/settings/TTS stack into server children (and can fail on
# frozen-only import gaps before the flag is ever checked).
import sys as _sys
import os as _os

if '--vibetype-api' in _sys.argv:
    from api.api import app as _api_app
    _host = _os.environ.get('VIBETYPE_API_HOST', '127.0.0.1')
    _port = int(_os.environ.get('VIBETYPE_API_PORT', '9031'))
    try:
        import waitress
        waitress.serve(_api_app, host=_host, port=_port, threads=4)
    except Exception:
        _api_app.run(host=_host, port=_port, threaded=True, use_reloader=False)
    raise SystemExit(0)

if '--vibetype-mcp' in _sys.argv:
    _sys.argv = [a for a in _sys.argv if a != '--vibetype-mcp']
    import MCP.vibetts_mcp_server as _mcp_server
    _mcp_host = _os.environ.get('VIBETYPE_MCP_HOST') or _os.environ.get('VIBETYPE_API_HOST', '127.0.0.1')
    _mcp_port = int(_os.environ.get('VIBETYPE_MCP_PORT') or _os.environ.get('VIBETYPE_API_PORT', '9032'))
    _srv, _http_app = _mcp_server.create_server(_mcp_host, _mcp_port)
    import uvicorn
    uvicorn.run(_http_app, host=_mcp_host, port=_mcp_port, log_level='info')
    raise SystemExit(0)

import tkinter as tk
import gui.theme_manager
from gui.tray_app import TrayApplication
from core import hotkey_handler
import subprocess
from core.config_manager import load_config
import os
import sys
import threading
import time
import requests

_api_proc = None
_stdout_thread = None
_stderr_thread = None

def _stream_pipe(prefix, pipe):
    try:
        for line in iter(pipe.readline, ''):
            if not line:
                break
            print(f"{prefix} {line.rstrip()}")
    except Exception:
        pass

def maybe_start_api_server():
    """Auto-start the API server via core.api_manager (single lifecycle owner).

    Settings Start/Stop and tray Exit/Restart all operate on this same
    instance through api_manager, so there is exactly one API server.
    """
    global _api_proc, _stdout_thread, _stderr_thread
    config = load_config()
    api_config = config.get('api', {})
    if not (api_config.get('enabled', True) and api_config.get('auto_start', False)):
        return
    import core.api_manager as api_manager

    host = str(api_config.get('host', '127.0.0.1'))
    port = int(api_config.get('port', 9031))
    print('Auto-starting API server...')
    _api_proc = api_manager.start_api_server()
    if _api_proc is None:
        print('API server did not start (disabled in settings).')
        return
    print(f'API server started in background with PID {_api_proc.pid}')
    # Stream logs to console so we see port/IP info from the API
    if _api_proc.stdout is not None:
        _stdout_thread = threading.Thread(target=_stream_pipe, args=('API stdout:', _api_proc.stdout), daemon=True)
        _stdout_thread.start()
    if _api_proc.stderr is not None:
        _stderr_thread = threading.Thread(target=_stream_pipe, args=('API stderr:', _api_proc.stderr), daemon=True)
        _stderr_thread.start()
    # Readiness probe (cheap /status; server only listens after Kokoro import)
    probe_host = '127.0.0.1' if host in ('0.0.0.0', '::') else host
    ready_url = f"http://{probe_host}:{port}/api/v1/status"
    ok = False
    for _ in range(40):  # up to ~20s (Kokoro import in the child takes a few seconds)
        if _api_proc.poll() is not None:
            break
        try:
            r = requests.get(ready_url, timeout=0.5)
            if r.status_code == 200:
                ok = True
                break
        except Exception:
            pass
        time.sleep(0.5)
    if _api_proc.poll() is not None:
        print(f'API server exited early with code {_api_proc.returncode} (see streamed logs above)')
    elif ok:
        print(f'API server is up: http://{probe_host}:{port} (status OK) and host={host}')
    else:
        print('API server is still starting; logs will appear above if there are issues.')

def main():
    """Main function to start VibeType with the correct, stable initialization order."""
    # Frozen (PyInstaller) child entry points: sys.executable is this exe, so
    # API/MCP subprocesses are spawned with internal flags instead of script paths.
    if '--vibetype-api' in sys.argv:
        from api.api import app as _api_app
        _host = os.environ.get('VIBETYPE_API_HOST', '127.0.0.1')
        _port = int(os.environ.get('VIBETYPE_API_PORT', '9031'))
        try:
            import waitress
            waitress.serve(_api_app, host=_host, port=_port, threads=4)
        except Exception:
            _api_app.run(host=_host, port=_port, threaded=True, use_reloader=False)
        return
    if '--vibetype-mcp' in sys.argv:
        import runpy
        sys.argv = [a for a in sys.argv if a != '--vibetype-mcp']
        _mcp_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'MCP', 'vibetts_mcp_server.py')
        runpy.run_path(_mcp_script, run_name='__main__')
        return
    # Dump Python stacks on native crashes (e.g. ORT/CUDA faults in TTS) so
    # hard deaths leave evidence in the log instead of vanishing silently.
    try:
        import faulthandler
        faulthandler.enable()
    except Exception:
        pass
    # User text (clipboard/selection) often contains characters like '→'
    # that crash print() on the default cp1252 console. Force UTF-8.
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding='utf-8', errors='backslashreplace')
        except Exception:
            pass
    # Timestamp every stdout line so the console/print log shows wall-clock
    # timing (hotkey -> record -> enhance -> transcribe -> first audio).
    # Logger output already carries timestamps via configure_logging format.
    try:
        from core.logging_utils import install_timestamped_stdout
        install_timestamped_stdout()
    except Exception:
        pass
    try:
        from core.logging_utils import configure_logging
        _log_file = configure_logging()
        if _log_file:
            print(f"Writing logs to {_log_file}")
    except Exception as _e:
        print(f"Logging setup failed, continuing without file log: {_e}")
    print("Starting VibeType...")

    # First-run detection (before anything can write the config file)
    try:
        from core.utils import get_config_path as _get_config_path
        _is_first_run = not os.path.exists(_get_config_path())
    except Exception:
        _is_first_run = False

    # Auto-start API server if enabled in config
    maybe_start_api_server()

    # 1. Create the single, shared root window.
    root = tk.Tk()

    # 2. Apply the theme to this specific root window.
    gui.theme_manager.apply_theme(root)

    # 3. Hide the root window so the app is tray-only.
    root.withdraw()

    # 4. Create the application instance, passing it the themed root window.
    app = TrayApplication(root)

    # 5. Start the background hotkey listener.
    print("Starting hotkey listener...")
    hotkey_handler.start_hotkey_listener()

    # 5b. First-run welcome (tray-only app is otherwise undiscoverable).
    if _is_first_run:
        def _first_run_welcome():
            try:
                from tkinter import messagebox as _mb
                if _mb.askyesno(
                    "Welcome to VibeType",
                    "VibeType runs from the system tray (the icon by the clock, ^ to reveal).\n\n"
                    "Dictation: Alt+CapsLock to start/stop speaking.\n"
                    "Right-click the tray icon for Settings, AI modes and more.\n\n"
                    "Open Settings now to pick your microphone and speaker?",
                ):
                    app._open_settings(open_tab="Audio I/O")
            except Exception as _e:
                print(f"First-run welcome failed: {_e}")
        root.after(800, _first_run_welcome)

    # 6. Run the main application loop.
    print("Starting application main loop...")
    app.run()

    print("VibeType stopped.")

if __name__ == "__main__":
    main()
