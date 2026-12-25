"""Exercise the Windows bundle and installation in a disposable directory."""
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
import deployment as d
from identity import seal, unlock
from package_cef import check

user = c.WinDLL("user32")
kernel = c.WinDLL("kernel32")
kernel.OpenProcess.restype = w.HANDLE
kernel.CloseHandle.argtypes = [w.HANDLE]
kernel.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, c.POINTER(w.DWORD)]


def window(root, title, proc):
    """Find only the Finch process inside this test's private folder."""
    found = []
    @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        hwnd = w.HWND(hwnd)
        name = c.create_unicode_buffer(512)
        user.GetWindowTextW(hwnd, name, len(name))
        if user.IsWindowVisible(hwnd) and name.value == title:
            pid = w.DWORD()
            user.GetWindowThreadProcessId(hwnd, c.byref(pid))
            h = kernel.OpenProcess(0x1000, False, pid.value)
            if h:
                try:
                    path = c.create_unicode_buffer(32768)
                    size = w.DWORD(len(path))
                    if kernel.QueryFullProcessImageNameW(h, 0, path, c.byref(size)):
                        exe = Path(path.value)
                        if exe.name == "Finch.exe" and exe.is_relative_to(root):
                            found.append(hwnd)
                finally:
                    kernel.CloseHandle(h)
        return True
    for _ in range(600):
        user.EnumWindows(visit, 0)
        if found:
            return found[0]
        if proc.poll() is not None:
            raise RuntimeError(f"Early exit {proc.returncode}")
        time.sleep(.1)
    raise TimeoutError(title)


def smoke(exe, root, portable):
    proc = subprocess.Popen([exe], cwd=exe.parent)
    if portable:
        dialog = window(root, "Finch CEF", proc)
        for event in (0x100, 0x101):
            assert user.PostMessageW(dialog, event, 13, 0)
    browser = window(root, "Finch  ·  Private browsing", proc)
    time.sleep(1)
    assert user.PostMessageW(browser, 0x10, 0, 0)
    assert proc.wait(timeout=40) == 0


def exercise(work, root):
    temp = root / "Temp"
    temp.mkdir()
    os.environ.update(LOCALAPPDATA=str(root / "Local"), TEMP=str(temp), TMP=str(temp))
    bundle = root / "USB drive" / "Finch CEF.exe"
    bundle.parent.mkdir()
    shutil.copyfile(work / "Finch-CEF-0.8.0.exe", bundle)
    smoke(bundle, root, True)
    data = bundle.parent / "Finch CEF Data"
    assert all((data / f).is_file() for f in d.CUSTOM)
    assert not (bundle.parent / "Finch Data").exists()
    print("PASS actual portable launch and data location", flush=True)
    source = work / "payload/Finch"
    d.ROOT = source
    d.CEF_BUNDLE = True
    sys.argv = [str(source / "Finch.exe"), "--bundle", str(bundle.parent)]
    _, target, portable = d.paths()
    assert target == root / "Local/Programs/Finch CEF" and data == portable
    snapshot = dict(bookmarks=["https://example.org/"], block=[], allow=[], tabs=[])
    (data / "Demo.finch").write_bytes(seal(snapshot, "a disposable test phrase"))
    (data / "filters.txt").write_text("||test.invalid^\n")
    (data / "Preferences.ini").write_text("[General]\nmultiComputerReminders=true\n")
    (data / "Cookies").write_text("exclude")
    (data / "unrelated.txt").write_text("exclude")
    menu = root / "Start Menu"
    with patch.object(d.QStandardPaths, "writableLocation", return_value=str(menu)), \
         patch.object(d.QMessageBox, "information"), patch.object(d.QProcess, "startDetached", return_value=(True, 1)) as launch:
        def install():
            box = QApplication.activeModalWidget()
            next(b for b in box.buttons() if b.text().replace("&", "") == "Install locally").click()
        QTimer.singleShot(100, install)
        assert d.choose() is None
        launch.assert_called_once()
    assert (menu / "Finch CEF.lnk").is_file()
    assert (menu / "Finch Vault.lnk").is_file()
    assert not list(target.rglob("*.fv"))
    subprocess.run([target / "Finch Vault.exe", "--self-test"], check=True, timeout=60)
    local = d.installed_data(target)
    assert not (local / "Cookies").exists() and not (local / "unrelated.txt").exists()
    assert unlock((local / "Demo.finch").read_bytes(), "a disposable test phrase") == snapshot
    for name in (*d.CUSTOM, "Preferences.ini"):
        assert (data / name).read_bytes() == (local / name).read_bytes()
    (local / "filters.txt").write_text("||local.invalid^\n")
    assert (data / "filters.txt").read_text() == "||test.invalid^\n"
    try:
        d.install(source, target, data)
    except ValueError:
        pass
    else:
        raise AssertionError("Existing installation overwritten")
    print("PASS per-user installation, shortcut, migration and isolation", flush=True)
    exe = target / "Finch.exe"
    smoke(exe, root, False)
    check(exe)
    print("PASS direct installed launch, sandbox, playback and desktop", flush=True)


if __name__ == "__main__":
    app = QApplication([])
    with tempfile.TemporaryDirectory(prefix="Finch modes ") as folder:
        exercise(Path(sys.argv[1]).resolve(), Path(folder).resolve())
