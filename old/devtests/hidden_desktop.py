# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Run a command on a Windows desktop of its own, never shown: its windows do not appear on the person's screen,
never take the focus, and its mouse and keys are not the person's. Usage: python hidden_desktop.py <command...>
(the exit code is the command's). Windows only; elsewhere the command runs as it is."""
import ctypes
import subprocess
import sys
from ctypes import wintypes

DESKTOP = "rmce_devtests"


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
                ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD),
                ("dwYCountChars", wintypes.DWORD), ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD)]


def run(cmd):
    if sys.platform != "win32":
        return subprocess.call(cmd)
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.CreateDesktopW.restype = wintypes.HANDLE
    GENERIC_ALL = 0x10000000
    desk = user32.CreateDesktopW(DESKTOP, None, None, 0, GENERIC_ALL, None)
    if not desk:
        print("hidden desktop not made (%d): the command runs on this desktop" % ctypes.GetLastError())
        return subprocess.call(cmd)
    si = STARTUPINFO()
    si.cb = ctypes.sizeof(si)
    si.lpDesktop = DESKTOP
    STARTF_USESTDHANDLES = 0x100
    si.dwFlags = STARTF_USESTDHANDLES
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    si.hStdInput = kernel32.GetStdHandle(-10)
    si.hStdOutput = kernel32.GetStdHandle(-11)
    si.hStdError = kernel32.GetStdHandle(-12)
    pi = PROCESS_INFORMATION()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))
    ok = kernel32.CreateProcessW(None, line, None, None, True, 0, None, None, ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        user32.CloseDesktop(desk)
        raise OSError("CreateProcess failed: %d" % ctypes.GetLastError())
    kernel32.WaitForSingleObject(pi.hProcess, 0xFFFFFFFF)
    code = wintypes.DWORD()
    kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
    for h in (pi.hProcess, pi.hThread):
        kernel32.CloseHandle(h)
    user32.CloseDesktop(desk)
    return code.value


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
