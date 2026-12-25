"""Check the integrity level of FinchCEF's own local test renderer on Windows."""
import ctypes as c
import os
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


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    proc = subprocess.Popen([sys.executable, root / 'cef_trial.py', 'media'], cwd=root)
    try:
        directory = {"stock": "build", "codecs": "build/codecs"}[os.getenv("FINCH_CEF_VARIANT", "stock")]
        query = """$app=(Resolve-Path OUTPUT/Release/FinchCEF.exe).Path
        for ($i=0;$i -lt 25;$i++) {
          $all=Get-CimInstance Win32_Process -Filter "Name='FinchCEF.exe'" | Where-Object ExecutablePath -eq $app
          $python=Get-CimInstance Win32_Process -Filter "ParentProcessId=PARENT AND Name='python.exe'"
          $browser=$all | Where-Object { $_.ParentProcessId -in @(PARENT,$python.ProcessId) }
          if ($browser) {
            $children=$all | Where-Object { $_.ParentProcessId -eq $browser.ProcessId -and $_.CommandLine -match '--type=renderer' }
            if ($children) {
              if ($children.CommandLine -match '--no-sandbox|--disable-sandbox') {exit 2}
              $children.ProcessId
              exit
            }
          }
          Start-Sleep -Milliseconds 100
        }
        exit 1"""
        pids = subprocess.check_output(['powershell.exe','-NoProfile','-Command',
                                        query.replace('PARENT', str(proc.pid)).replace('OUTPUT', directory)],
                                       cwd=root, text=True)
        if not pids.strip():
            raise RuntimeError('No renderer observed')
        for pid in pids.split():
            check(int(pid))
    finally:
        code = proc.wait(timeout=45)
        print('Playback diagnostic exit', code)
    raise SystemExit(code)
