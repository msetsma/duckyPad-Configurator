"""Run a subprocess so a timeout ends its whole process tree on every platform.

On Windows, the child starts suspended, is assigned to a fresh Job Object without
``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``, and is then resumed. No helper can escape
before assignment, normal completion leaves intentional background daemons alive
(such as ``git fsmonitor--daemon`` or ``git gc --auto``), and a timeout ends the
entire job so helpers holding stdout or stderr pipes cannot hang the caller.

On POSIX, the child runs in a new session so a timeout signals its whole process
group, while normal completion leaves detached daemons untouched.
"""

import os
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from contextlib import suppress


__all__ = ['restore_pyinstaller_env', 'run_bounded']

_CLEANUP_TIMEOUT_S = 2.0
_POSIX_TERM_GRACE_S = 0.2
_PYINSTALLER_LIB_VARS = (
    'LD_LIBRARY_PATH',
    'DYLD_LIBRARY_PATH',
    'DYLD_FRAMEWORK_PATH',
    'DYLD_FALLBACK_LIBRARY_PATH',
    'DYLD_FALLBACK_FRAMEWORK_PATH',
)


def restore_pyinstaller_env(env: dict[str, str], *, frozen: bool | None = None) -> dict[str, str]:
    """Restore library search paths changed by PyInstaller before starting external programs.

    In a frozen build, restores ``<VAR>`` from ``<VAR>_ORIG`` when present, and removes
    PyInstaller's ``LD_LIBRARY_PATH`` / ``DYLD_*`` entries when no ``_ORIG`` was saved.
    """
    is_frozen = bool(getattr(sys, 'frozen', False)) if frozen is None else frozen
    if not is_frozen:
        return env
    restored: set[str] = set()
    for orig_key in [k for k in env if k.endswith('_ORIG') and (k == 'LD_LIBRARY_PATH_ORIG' or k.startswith('DYLD_'))]:
        base = orig_key.removesuffix('_ORIG')
        env[base] = env.pop(orig_key)
        restored.add(base)
    for key in _PYINSTALLER_LIB_VARS:
        if key not in restored:
            env.pop(key, None)
    return env


def _close_pipes(proc: subprocess.Popen[bytes]) -> None:
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is not None:
            with suppress(OSError):
                stream.close()


def _drain_after_kill(proc: subprocess.Popen[bytes]) -> None:
    try:
        proc.communicate(timeout=_CLEANUP_TIMEOUT_S)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        _close_pipes(proc)
        with suppress(subprocess.TimeoutExpired, OSError):
            proc.wait(timeout=0.5)


if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes

    _CREATE_SUSPENDED = 0x00000004
    _TH32CS_SNAPTHREAD = 0x00000004
    _THREAD_SUSPEND_RESUME = 0x0002
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001
    _INVALID_HANDLE = ctypes.c_void_p(-1).value
    _RESUME_FAILED = 0xFFFFFFFF

    class _ThreadEntry32(ctypes.Structure):
        _fields_ = [
            ('dwSize', wintypes.DWORD),
            ('cntUsage', wintypes.DWORD),
            ('th32ThreadID', wintypes.DWORD),
            ('th32OwnerProcessID', wintypes.DWORD),
            ('tpBasePri', wintypes.LONG),
            ('tpDeltaPri', wintypes.LONG),
            ('dwFlags', wintypes.DWORD),
        ]

    _kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.TerminateJobObject.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.Thread32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32)]
    _kernel32.Thread32First.restype = wintypes.BOOL
    _kernel32.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ThreadEntry32)]
    _kernel32.Thread32Next.restype = wintypes.BOOL
    _kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenThread.restype = wintypes.HANDLE
    _kernel32.ResumeThread.argtypes = [wintypes.HANDLE]
    _kernel32.ResumeThread.restype = wintypes.DWORD

    def _win_last_error(action: str) -> OSError:
        code = ctypes.get_last_error()
        return OSError(None, f'{action} failed ({code})', None, code)

    def _win_assign_to_job(job: int, pid: int) -> None:
        handle = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
        if not handle:
            raise _win_last_error('OpenProcess')
        try:
            if not _kernel32.AssignProcessToJobObject(job, handle):
                raise _win_last_error('AssignProcessToJobObject')
        finally:
            _kernel32.CloseHandle(handle)

    def _win_resume_primary_thread(pid: int) -> None:
        snapshot = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPTHREAD, 0)
        if snapshot in (None, 0, _INVALID_HANDLE):
            raise _win_last_error('CreateToolhelp32Snapshot')
        try:
            entry = _ThreadEntry32()
            entry.dwSize = ctypes.sizeof(_ThreadEntry32)
            resumed = 0
            ok = _kernel32.Thread32First(snapshot, ctypes.byref(entry))
            while ok:
                if entry.th32OwnerProcessID == pid:
                    thread = _kernel32.OpenThread(_THREAD_SUSPEND_RESUME, False, entry.th32ThreadID)
                    if not thread:
                        raise _win_last_error('OpenThread')
                    try:
                        if _kernel32.ResumeThread(thread) == _RESUME_FAILED:
                            raise _win_last_error('ResumeThread')
                        resumed += 1
                    finally:
                        _kernel32.CloseHandle(thread)
                ok = _kernel32.Thread32Next(snapshot, ctypes.byref(entry))
            if resumed == 0:
                raise OSError(f'No suspended thread found for process {pid}')
        finally:
            _kernel32.CloseHandle(snapshot)

    def _run_windows(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None, timeout: float | None
    ) -> subprocess.CompletedProcess[bytes]:
        job = _kernel32.CreateJobObjectW(None, None)
        if not job:
            raise _win_last_error('CreateJobObjectW')
        proc: subprocess.Popen[bytes] | None = None
        try:
            proc = subprocess.Popen(
                args,
                stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                creationflags=subprocess.CREATE_NO_WINDOW | _CREATE_SUSPENDED,
            )
            _win_assign_to_job(job, proc.pid)
            _win_resume_primary_thread(proc.pid)
            stdout, stderr = proc.communicate(input=input_bytes, timeout=timeout)
            return subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
        except BaseException:
            _kernel32.TerminateJobObject(job, 1)  # dpc-89q
            if proc is not None:
                if proc.poll() is None:
                    with suppress(OSError):
                        proc.kill()
                _drain_after_kill(proc)
            raise
        finally:
            _kernel32.CloseHandle(job)

else:

    def _kill_process_group(pgid: int, sig: int) -> None:
        with suppress(ProcessLookupError, PermissionError, OSError):
            os.killpg(pgid, sig)

    def _run_posix(
        args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None, timeout: float | None
    ) -> subprocess.CompletedProcess[bytes]:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(input=input_bytes, timeout=timeout)
            return subprocess.CompletedProcess(args, proc.returncode, stdout, stderr)
        except BaseException:
            _kill_process_group(proc.pid, signal.SIGTERM)  # dpc-89q
            with suppress(subprocess.TimeoutExpired, OSError, ValueError):
                proc.communicate(timeout=_POSIX_TERM_GRACE_S)
            _kill_process_group(proc.pid, signal.SIGKILL)
            if proc.poll() is None:
                with suppress(OSError):
                    proc.kill()
            _drain_after_kill(proc)
            raise


def run_bounded(
    args: Sequence[str], *, env: Mapping[str, str], input_bytes: bytes | None = None, timeout: float | None = None
) -> subprocess.CompletedProcess[bytes]:
    """Run ``args`` and terminate its whole process tree if it exceeds ``timeout``."""
    if sys.platform == 'win32':
        return _run_windows(args, env=env, input_bytes=input_bytes, timeout=timeout)
    return _run_posix(args, env=env, input_bytes=input_bytes, timeout=timeout)
