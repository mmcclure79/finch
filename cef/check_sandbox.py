"""Check the integrity level of FinchCEF's own local test renderer on Windows."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import subprocess
import sys


kernel = c.WinDLL('kernel32', use_last_error=True)
security = c.WinDLL('advapi32', use_last_error=True)
kernel.OpenProcess.restype = w.HANDLE
kernel.CloseHandle.argtypes = [w.HANDLE]
security.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
security.GetTokenInformation.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)]
security.GetSidSubAuthority.argtypes = [c.c_void_p, w.DWORD]
security.GetSidSubAuthority.restype = c.POINTER(w.DWORD)


def check(pid):
    process = kernel.OpenProcess(0x1000, False, pid)
    token = w.HANDLE()
    try:
        if not process or not security.OpenProcessToken(process, 8, c.byref(token)):
            raise c.WinError(c.get_last_error())
        buf = c.create_string_buffer(512)
        size = w.DWORD()
        if not security.GetTokenInformation(token, 25, buf, len(buf), c.byref(size)):
            raise c.WinError(c.get_last_error())
        label = c.c_void_p.from_buffer(buf)
        level = security.GetSidSubAuthority(label, 0)[0]
        print("Renderer integrity RID", level)
        if level > 4096:
            raise RuntimeError("Renderer above low integrity")
    finally:
        if token:
            kernel.CloseHandle(token)
        if process:
            kernel.CloseHandle(process)


def verify_host(pid, exe):
    query = """
      $ErrorActionPreference='Stop'
      $app=(Resolve-Path -LiteralPath 'HOST_PATH').Path
      $children=Get-CimInstance Win32_Process -Filter "ParentProcessId=PARENT" |
        Where-Object { $_.ExecutablePath -eq $app -and $_.CommandLine -match '--type=renderer' }
      if (!$children) {exit 1}
      if ($children.CommandLine -match '--no-sandbox|--disable-sandbox') {exit 2}
      $children.ProcessId
    """.replace("PARENT", str(pid)).replace("HOST_PATH", str(exe).replace("'", "''"))
    system = c.create_unicode_buffer(32768)
    if not kernel.GetSystemDirectoryW(system, len(system)):
        raise c.WinError()
    shell = Path(system.value) / "WindowsPowerShell/v1.0/powershell.exe"
    pids = subprocess.check_output([shell, '-NoProfile', '-NonInteractive', '-Command', query],
                                   text=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    if not pids.strip():
        raise RuntimeError('No renderer observed')
    for child in pids.split():
        check(int(child))


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from cef_trial import run
    raise SystemExit(run('media', check_host=verify_host))
