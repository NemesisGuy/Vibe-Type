# core/process_job.py
"""Windows Job Object so child servers die with the parent — even on hard kill.

Assign spawned children (API/MCP subprocesses) to a job with
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE; when this process dies by any means
(clean exit, TerminateProcess, crash), the OS closes our job handle and
terminates every assigned child. Without this, hard kills orphan the
servers holding ports 9031/9032 (observed repeatedly).

Best-effort only: any failure is logged and spawning continues unassigned.
The extended-limit struct is passed as a raw 144-byte buffer (verified
against SetInformationJobObject on this Windows build; JOBOBJECT_BASIC_LIMIT_INFORMATION
ends at offset 64, LimitFlags is the ULONG at offset 16).
"""
import ctypes
import ctypes.wintypes as wintypes
import logging
import threading

logger = logging.getLogger(__name__)

_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JobObjectExtendedLimitInformation = 9
_EXTended_LIMIT_SIZE = 144
_LIMIT_FLAGS_OFFSET = 16
_PROCESS_SET_QUOTA = 0x0100
_PROCESS_TERMINATE = 0x0001
_PROCESS_DUP_HANDLE = 0x0040

_job_handle = None
_job_lock = threading.Lock()


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.restype = wintypes.BOOL
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def _ensure_job():
    global _job_handle
    with _job_lock:
        if _job_handle:
            return _job_handle
        k = _kernel32()
        job = k.CreateJobObjectW(None, None)
        if not job:
            logger.warning(f"CreateJobObjectW failed (err={ctypes.get_last_error()}); children unassigned")
            return None
        buf = ctypes.create_string_buffer(_EXTended_LIMIT_SIZE)
        ctypes.cast(ctypes.byref(buf, _LIMIT_FLAGS_OFFSET), ctypes.POINTER(ctypes.c_uint32))[0] = \
            _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(job, _JobObjectExtendedLimitInformation, buf, _EXTended_LIMIT_SIZE):
            logger.warning(f"SetInformationJobObject(KILL_ON_JOB_CLOSE) failed (err={ctypes.get_last_error()}); children unassigned")
            k.CloseHandle(job)
            return None
        _job_handle = job
        logger.info("Created kill-on-close Job Object for child processes")
        return job


def assign_child_to_job(popen_or_pid):
    """Assign a spawned child process to the kill-on-close job. Returns True on success."""
    if popen_or_pid is None:
        return False
    try:
        job = _ensure_job()
        if not job:
            return False
        k = _kernel32()
        handle = getattr(popen_or_pid, "_handle", None)
        opened = False
        if handle is None:
            pid = getattr(popen_or_pid, "pid", popen_or_pid)
            handle = k.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE | _PROCESS_DUP_HANDLE, False, int(pid))
            opened = True
            if not handle:
                logger.warning(f"OpenProcess failed for child pid={pid} (err={ctypes.get_last_error()})")
                return False
        try:
            ok = k.AssignProcessToJobObject(job, handle)
            if not ok:
                logger.warning(f"AssignProcessToJobObject failed (err={ctypes.get_last_error()})")
            return bool(ok)
        finally:
            if opened:
                k.CloseHandle(handle)
    except Exception as e:
        logger.warning(f"assign_child_to_job failed: {e}")
        return False
