"""Windows frozen CEF entry. Only the NSIS wrapper passes --bundle."""
import ctypes
import os
import subprocess
import sys

from rules import ROOT, CEF_BUNDLE


def main():
    if not CEF_BUNDLE:
        raise SystemExit("Missing packaged CEF host.")
    from cef_desktop import main as desktop
    import deployment
    from PyQt6.QtWidgets import QApplication, QMessageBox
    # Do not pass PyInstaller's private DLL search directory to native children.
    if not ctypes.windll.kernel32.SetDllDirectoryW(None):
        raise ctypes.WinError()
    os.chdir(ROOT)
    try:
        deployment.prepare_cef(ROOT / "cef")
    except (OSError, ValueError, subprocess.SubprocessError):
        if sys.argv[1:] not in (["--check-playback"], ["--self-test"]):
            app = QApplication([])
            QMessageBox.critical(None, "Finch CEF", "Cannot prepare the sandbox runtime. Use a local NTFS drive.")
        return 2
    if sys.argv[1:] == ["--check-playback"]:
        from cef.check_sandbox import verify_host
        from cef_trial import run
        return run("media", variant="codecs", check_host=verify_host)
    if sys.argv[1:] == ["--self-test"]:
        from test_cef_desktop import main as check_desktop
        try:
            check_desktop()
        except Exception as error:
            # Identify the failed test line without logging URLs or profile data.
            import traceback
            frames = traceback.extract_tb(error.__traceback__)
            for frame in reversed(frames):
                if frame.filename.endswith("test_cef_desktop.py") and frame.name != "wait":
                    return 1000 + frame.lineno
            return 3
        return 0
    return desktop()


if __name__ == "__main__":
    sys.exit(main())
