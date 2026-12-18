"""Process memory probes with explicit metric labels.

Order of preference: psutil (if installed) -> Windows ``GetProcessMemoryInfo`` via
ctypes -> ``resource.getrusage`` (POSIX, own process only). Every reading carries
its *kind* so reports never mix e.g. working set with Python allocations.
"""
from __future__ import annotations

import os
import sys

try:  # optional dependency
    import psutil  # type: ignore
except Exception:  # pragma: no cover - depends on environment
    psutil = None

_WIN = sys.platform == 'win32'

if _WIN:
    import ctypes
    from ctypes import wintypes

    class _PMC(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD),
                    ('PeakWorkingSetSize', ctypes.c_size_t), ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t), ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t), ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t), ('PeakPagefileUsage', ctypes.c_size_t)]

    _k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _psapi = ctypes.WinDLL('psapi', use_last_error=True)
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _k32.GetCurrentProcess.restype = wintypes.HANDLE
    _psapi.GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PMC), wintypes.DWORD)
    _psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    _QUERY = 0x0400 | 0x0010  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
    _QUERY_LIMITED = 0x1000

    def _win_counters(pid: int | None):
        own = pid is None or pid == os.getpid()
        handle = _k32.GetCurrentProcess() if own else (
            _k32.OpenProcess(_QUERY, False, pid) or _k32.OpenProcess(_QUERY_LIMITED, False, pid))
        if not handle:
            return None
        try:
            counters = _PMC()
            counters.cb = ctypes.sizeof(_PMC)
            if not _psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
                return None
            return counters.WorkingSetSize, counters.PeakWorkingSetSize
        finally:
            if not own:
                _k32.CloseHandle(handle)


def current_rss(pid: int | None = None):
    """(bytes, kind) of the current resident/working set, or (None, 'N/A')."""
    if psutil is not None:
        try:
            return psutil.Process(pid).memory_info().rss, 'rss_psutil'
        except Exception:
            pass
    if _WIN:
        values = _win_counters(pid)
        if values:
            return values[0], 'working_set_win32'
    if pid is None and sys.platform.startswith('linux'):
        try:
            with open('/proc/self/statm') as handle:
                pages = int(handle.read().split()[1])
            return pages * os.sysconf('SC_PAGE_SIZE'), 'rss_proc_statm'
        except Exception:
            pass
    return None, 'N/A'


def peak_rss(pid: int | None = None):
    """(bytes, kind) of the OS-tracked process peak, or (None, 'N/A')."""
    if _WIN:
        values = _win_counters(pid)
        if values:
            return values[1], 'peak_working_set_win32_os_tracked'
    if psutil is not None:
        try:
            info = psutil.Process(pid).memory_info()
            if hasattr(info, 'peak_wset'):
                return info.peak_wset, 'peak_working_set_psutil_os_tracked'
        except Exception:
            pass
    if pid is None:
        try:
            import resource
            value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            return value * (1 if sys.platform == 'darwin' else 1024), 'ru_maxrss_os_tracked'
        except Exception:
            pass
    return None, 'N/A'


def probe_available() -> bool:
    return current_rss()[0] is not None


# ----- process trees (venv launchers on Windows spawn the real interpreter) -------
if _WIN:
    class _PE32(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_void_p), ('th32ModuleID', wintypes.DWORD),
                    ('cntThreads', wintypes.DWORD), ('th32ParentProcessID', wintypes.DWORD),
                    ('pcPriClassBase', ctypes.c_long), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', ctypes.c_char * 260)]

    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    _k32.Process32First.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PE32))
    _k32.Process32Next.argtypes = (wintypes.HANDLE, ctypes.POINTER(_PE32))

    def _parent_map():
        snap = _k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return {}
        try:
            entry = _PE32()
            entry.dwSize = ctypes.sizeof(_PE32)
            out = {}
            ok = _k32.Process32First(snap, ctypes.byref(entry))
            while ok:
                out[entry.th32ProcessID] = entry.th32ParentProcessID
                ok = _k32.Process32Next(snap, ctypes.byref(entry))
            return out
        finally:
            _k32.CloseHandle(snap)


def process_tree(pid: int) -> list:
    """pid plus all live descendants (best effort; [pid] if enumeration unavailable)."""
    if psutil is not None:
        try:
            return [pid] + [c.pid for c in psutil.Process(pid).children(recursive=True)]
        except Exception:
            return [pid]
    if _WIN:
        parents = _parent_map()
        tree, frontier = [pid], [pid]
        while frontier:
            current = frontier.pop()
            for child, parent in parents.items():
                if parent == current and child not in tree and child != 0:
                    tree.append(child)
                    frontier.append(child)
        return tree
    return [pid]


def tree_rss(pids: list):
    """Sum of current working set/RSS over the given processes, or (None, 'N/A')."""
    total, kind = None, 'N/A'
    for pid in pids:
        value, k = current_rss(pid)
        if value is not None:
            total = (total or 0) + value
            kind = k
    return total, kind


def kill_tree(proc) -> None:
    """Kill a subprocess.Popen and its descendants."""
    if _WIN:
        import subprocess
        subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)], capture_output=True)
    elif psutil is not None:
        try:
            for child in psutil.Process(proc.pid).children(recursive=True):
                child.kill()
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass
