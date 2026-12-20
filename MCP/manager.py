import logging
import subprocess
import sys
import os
import threading
from core.config_manager import load_config


logger = logging.getLogger(__name__)

class MCPManager:
    """Launches and supervises the MCP HTTP server subprocess."""

    def __init__(self):
        """Initialize process handles and log streaming state."""
        self.proc = None
        self.log_callback = None
        self._stdout_thread = None
        self._stderr_thread = None
        self._callback_failure_logged = False

    def set_log_callback(self, callback):
        """Register a callable to receive stdout/stderr lines from MCP."""
        self.log_callback = callback
        self._callback_failure_logged = False

    def _read_stream(self, stream):
        """Continuously forward a subprocess stream to the registered callback."""
        try:
            for line in iter(stream.readline, ''):
                if not line:
                    break
                if self.log_callback:
                    try:
                        self.log_callback(line.rstrip())
                    except Exception as exc:
                        if not self._callback_failure_logged:
                            logger.warning(
                                "MCP log callback failed; suppressing further errors: %s",
                                exc,
                                exc_info=True,
                            )
                            self._callback_failure_logged = True
        except Exception as exc:
            logger.debug("MCP stream reader exited: %s", exc)

    def start(self):
        """Start the MCP subprocess if it is not already running."""
        if self.proc and self.proc.poll() is None:
            print("MCP already running.")
            return
        env = os.environ.copy()
        env.setdefault("PYTHONIOENCODING", "utf-8")
        # Force unbuffered output so GUI receives lines immediately
        env.setdefault("PYTHONUNBUFFERED", "1")
        # Ensure PYTHONPATH includes project root for local imports
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        env["PYTHONPATH"] = project_root + os.pathsep + env.get("PYTHONPATH", "")
        # MCP bind settings live under their own names; never inherit the
        # REST API's host (which may be 0.0.0.0) for the MCP bind.
        cfg = load_config()
        mcp_cfg = cfg.get('mcp', {})
        env['VIBETYPE_MCP_HOST'] = str(mcp_cfg.get('host', '127.0.0.1'))
        env['VIBETYPE_MCP_PORT'] = str(mcp_cfg.get('port', 9032))
        # Use vibetts_mcp_server.py to avoid import collision with the 'mcp' package
        server_script = os.path.join("MCP", "vibetts_mcp_server.py")
        # Frozen (PyInstaller): sys.executable is the app exe; use internal flag.
        if getattr(sys, 'frozen', False):
            mcp_cmd = [sys.executable, '--vibetype-mcp']
        else:
            mcp_cmd = [sys.executable, server_script]
        self.proc = subprocess.Popen(
            mcp_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            cwd=project_root  # Set working directory to project root
        )
        try:
            from core.process_job import assign_child_to_job
            assign_child_to_job(self.proc)
        except Exception:
            pass
        print("MCP started with PID:", self.proc.pid)
        if self.log_callback:
            self._stdout_thread = threading.Thread(target=self._read_stream, args=(self.proc.stdout,), daemon=True)
            self._stderr_thread = threading.Thread(target=self._read_stream, args=(self.proc.stderr,), daemon=True)
            self._stdout_thread.start()
            self._stderr_thread.start()

    def stop(self):
        """Terminate the MCP subprocess and reset thread references."""
        if not self.proc:
            print("MCP not running.")
            return
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        print("MCP stopped.")
        self.proc = None
        self._stdout_thread = None
        self._stderr_thread = None

    def restart(self):
        """Restart the MCP subprocess by stopping and starting it again."""
        self.stop()
        self.start()

    def is_running(self):
        """Return True when the MCP subprocess is alive."""
        return self.proc is not None and self.proc.poll() is None
