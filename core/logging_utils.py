"""Centralised logging configuration for VibeType."""

from __future__ import annotations

import logging
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core.utils import get_config_path


class TimestampedStream:
    """Wrap a text stream, prefixing each new line with `[HH:MM:SS.mmm] `.

    Logger output already carries ``%(asctime)s`` via configure_logging, but
    plain ``print()`` output (the console log users actually watch) had no
    timestamps, making latency (hotkey -> record -> enhance -> transcribe ->
    first audio) impossible to read off. This wrapper timestamps stdout lines
    as they are written, including lines split across multiple write() calls.
    """

    def __init__(self, base):
        self._base = base
        self._at_line_start = True
        self._lock = threading.Lock()

    def write(self, s):
        if not isinstance(s, str):
            return self._base.write(s)
        if not s:
            return 0
        with self._lock:
            out = []
            for ch in s:
                if self._at_line_start and ch not in ("\r", "\n"):
                    out.append(f"[{datetime.now().strftime('%H:%M:%S.%f')[:-3]}] ")
                out.append(ch)
                self._at_line_start = ch == "\n"
            self._base.write("".join(out))
        return len(s)

    def flush(self):
        return self._base.flush()

    def __getattr__(self, name):
        if name == "_base":
            raise AttributeError(name)
        return getattr(self._base, name)


def install_timestamped_stdout():
    """Wrap sys.stdout in a TimestampedStream (idempotent). Returns success."""
    try:
        if sys.stdout is None or isinstance(sys.stdout, TimestampedStream):
            return False
        sys.stdout = TimestampedStream(sys.stdout)
        return True
    except Exception:
        return False


def configure_logging() -> Path | None:
    """Configure application-wide logging to both console and a rotating file.

    Returns
    -------
    Path | None
        The path to the log file if it could be created, otherwise ``None``.
    """

    config_path = Path(get_config_path())
    logs_dir = config_path.parent / "logs"
    log_file: Path | None = None

    handlers: list[logging.Handler] = [logging.StreamHandler()]

    try:
        logs_dir.mkdir(parents=True, exist_ok=True)
        log_file = logs_dir / "vibetype.log"
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,  # 5 MB per file
            backupCount=3,
            encoding="utf-8",
        )
        handlers.append(file_handler)
    except OSError:
        # Fall back to console-only logging if the file cannot be created.
        log_file = None

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )

    logging.getLogger(__name__).debug("Logging configured. File handler active: %s", bool(log_file))

    return log_file
