"""Freeze and package a verified x64 CEF host and Qt Widgets shell for Windows."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "build/codecs/Release"
FILES = """FinchCEF.dll FinchCEF.exe libcef.dll chrome_elf.dll icudtl.dat
chrome_100_percent.pak chrome_200_percent.pak resources.pak v8_context_snapshot.bin
d3dcompiler_47.dll dxcompiler.dll vk_swiftshader_icd.json vk_swiftshader.dll vulkan-1.dll""".split()


def freeze(work, sdk):
    work.mkdir(parents=True, exist_ok=False)
    if not (sdk / "Release/libcef.dll").is_file():
        raise ValueError("Missing CEF SDK")
    vault = ROOT.parents[2] / "Vault"
    for name in ("Build/build.py", "Source/main.py", "Source/storage.py", "Source/browser_import.py",
                 "Source/Finch.ico", "Source/Finch.png", "Source/theme.qss"):
        dest = work / "Vault" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(vault / name, dest)
    import filecmp
    if not filecmp.cmp(sdk / "Release/libcef.dll", ENGINE / "libcef.dll", shallow=False):
        raise ValueError("Host runtime differs from the supplied SDK")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--onedir", "--windowed", "--noupx",
                    "--name", "Finch", "--icon", ROOT / "Finch.ico",
                    "--exclude-module", "PyQt6.QtWebEngineCore",
                    "--exclude-module", "PyQt6.QtWebEngineWidgets",
                    "--exclude-module", "PyQt6.QtWebEngineQuick",
                    "--distpath", work / "payload", "--workpath", work / "freeze",
                    "--paths", work / "Vault/Source", "--hidden-import", "storage",
                    "--specpath", work, "--paths", ROOT, ROOT / "cef_windows.py"],
                   check=True, cwd=ROOT)
    app = work / "payload/Finch"
    if any(app.rglob("*WebEngine*")):
        raise ValueError("Unexpected Qt WebEngine runtime")
    for name in ("Finch.png", "Finch.ico", "MEDIA.md", "IDENTITY.md", "PORTABLE.md", "changes.txt",
                 "domains.txt", "filters.txt", "allow.txt", "easyprivacy.txt", "easylist.txt"):
        shutil.copy2(ROOT / name, app)
    shutil.copy2(ROOT / "cef/README.md", app / "CEF.md")
    runtime = app / "cef"
    runtime.mkdir()
    for name in FILES:
        shutil.copy2(ENGINE / name, runtime)
    shutil.copy2(sdk / "LICENSE.txt", runtime)
    shutil.copy2(ROOT / "cef/media.html", runtime)
    (runtime / "locales").mkdir()
    for pak in (ENGINE / "locales").glob("*.pak"):
        shutil.copy2(pak, runtime / "locales")
    if not (runtime / "locales/en-US.pak").is_file():
        raise ValueError("Missing CEF locale")
    return app


def check(exe):
    for arg in ("--check-playback", "--self-test"):
        print("Testing", exe, arg, flush=True)
        subprocess.run([exe, arg], check=True, timeout=180, cwd=exe.parent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--makensis", type=Path, default=Path(r"C:\Program Files (x86)\NSIS\makensis.exe"))
    args = parser.parse_args()
    work = args.work.resolve()
    app = freeze(work, args.sdk.resolve())
    vault_build = work / "Vault/Build/build.py"
    subprocess.run([sys.executable, vault_build, app], check=True)
    check(app / "Finch.exe")
    output = work / "Finch-CEF-0.8.0.exe"
    subprocess.run([args.makensis, "/V2", f"/DFINCH_PAYLOAD={app}", f"/DFINCH_OUTPUT={output}",
                    "windows.nsi"], check=True, cwd=ROOT)
    check(output)
    subprocess.run([sys.executable, ROOT / "test_cef_package.py", work], check=True, cwd=ROOT)
    print("Verified", output)
