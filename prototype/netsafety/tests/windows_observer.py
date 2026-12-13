"""Ask Windows, not our own code, what the browser processes are doing."""

import ctypes
import os
import subprocess
import threading
from ctypes import wintypes

MEDIUM_INTEGRITY = 0x2000  # normal programs; sandboxed browser processes run below this

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)


class ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
advapi32.OpenProcessToken.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
advapi32.GetTokenInformation.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD)]
advapi32.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
advapi32.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
advapi32.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
advapi32.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]


def list_processes():
    """Return (pid, parent_pid, exe_name) for every running process."""
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # 0x2 = processes
    entry = ProcessEntry()
    entry.dwSize = ctypes.sizeof(ProcessEntry)
    processes = []
    more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
    while more:
        processes.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
        more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    kernel32.CloseHandle(snapshot)
    return processes


def browser_pids():
    """Browser processes started, directly or indirectly, by this Python process."""
    processes = list_processes()
    family = {os.getpid()}
    while True:
        children = {pid for pid, parent, _ in processes if parent in family} - family
        if not children:
            break
        family |= children
    return {
        pid for pid, _, name in processes
        if pid in family and ("chrom" in name.lower() or "headless" in name.lower())
    }


def integrity_level(pid):
    """Windows trust level of a process, or None if it cannot be read."""
    process = kernel32.OpenProcess(0x1000, False, pid)  # limited query rights only
    if not process:
        return None
    token = wintypes.HANDLE()
    try:
        if not advapi32.OpenProcessToken(process, 0x0008, ctypes.byref(token)):
            return None
        buffer = ctypes.create_string_buffer(256)
        needed = wintypes.DWORD()
        # 25 = TokenIntegrityLevel
        if not advapi32.GetTokenInformation(token, 25, buffer, 256, ctypes.byref(needed)):
            return None
        sid = ctypes.c_void_p.from_buffer(buffer).value
        last = advapi32.GetSidSubAuthorityCount(sid)[0] - 1
        return advapi32.GetSidSubAuthority(sid, last)[0]
    finally:
        if token:
            kernel32.CloseHandle(token)
        kernel32.CloseHandle(process)


def parse_netstat(text):
    """Return (remote_address, pid) for TCP rows that have a remote end."""
    rows = []
    for line in text.splitlines():
        words = line.split()
        if len(words) == 5 and words[0] == "TCP" and not words[2].endswith(":0"):
            rows.append((words[2], int(words[4])))
    return rows


class ConnectionWatcher:
    """Poll netstat in the background. This is sampling: very short connections can be missed."""

    def __enter__(self):
        self.samples = 0
        self._rows = set()
        self._pids = set()
        self._running = True
        self._thread = threading.Thread(target=self._poll, daemon=True)
        self._thread.start()
        return self

    def _poll(self):
        while self._running:
            self._pids |= browser_pids()
            output = subprocess.run(["netstat", "-ano"], capture_output=True,
                                    text=True, errors="replace").stdout
            self._rows.update(parse_netstat(output))
            self.samples += 1

    def __exit__(self, *exception_details):
        self._running = False
        self._thread.join()

    def browser_remotes(self):
        return {remote for remote, pid in self._rows if pid in self._pids}
