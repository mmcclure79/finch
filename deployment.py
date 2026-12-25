"""One launcher, with separate portable and per-user data locations."""
import os
import shutil
import sys
import tempfile
from pathlib import Path
from PyQt6.QtCore import QFile, QProcess, QStandardPaths, Qt
from PyQt6.QtWidgets import QMessageBox
from rules import ROOT, CEF_BUNDLE

WIN = sys.platform == "win32"
MAC = sys.platform == "darwin"
CUSTOM = ("domains.txt", "allow.txt", "filters.txt")
DATA_FILES = CUSTOM + ("Preferences.ini", "Startup.finch")


def paths():
    home = Path.home()
    if WIN:
        target = Path(os.environ["LOCALAPPDATA"]) / "Programs" / ("Finch CEF" if CEF_BUNDLE else "Finch")
        source = ROOT
        base = Path(sys.argv[2]).resolve() if len(sys.argv) == 3 and sys.argv[1] == "--bundle" else ROOT
    elif MAC:
        target = home / "Applications" / "Finch.app"
        source = ROOT.parents[1]
        base = source.parent
    else:
        target = home / ".local/opt/Finch"
        source = base = ROOT
    return source, target, base / ("Finch CEF Data" if CEF_BUNDLE else "Finch Data")


def installed_data(target):
    if MAC:
        return Path.home() / "Library/Application Support/FinchBrowser/Data"
    return target / "Finch Data"


def copy_data(old, new):
    new.mkdir(parents=True, exist_ok=False, mode=0o700)
    names = set(DATA_FILES)
    if old.is_symlink() or old.is_junction():
        raise ValueError("Cannot import a linked data folder.")
    if old.is_dir():
        names.update(f.name for f in old.iterdir() if f.suffix.lower() == ".finch")
    for name in names:
        file = old / name
        if file.is_symlink():
            raise ValueError(f"Cannot migrate a link for {name}.")
        if file.is_file():
            shutil.copyfile(file, new / name)


def install(source, target, data):
    if target.exists() or target.is_symlink():
        raise ValueError(f"Installation already exists. Open it directly.\n{target}")
    if source.resolve() in target.resolve().parents:
        raise ValueError("Move the portable folder outside the installation location first.")
    dest = installed_data(target)
    if MAC and dest.exists():
        raise ValueError(f"Existing data found. Nothing overwritten.\n{dest}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".finch-") as temp:
        stage = Path(temp) / target.name
        def ignore(folder, names):
            if Path(folder) != source:
                return []
            if MAC:
                return [n for n in names if n != "Contents"]
            packaged = {"Finch.exe" if WIN else "Finch", "_internal", "Feather",
                        "Finch.png", "Finch.ico", "IDENTITY.md", "MEDIA.md", "PORTABLE.md",
                        "easylist.txt", "easyprivacy.txt", *CUSTOM}
            if CEF_BUNDLE:
                packaged.update({"Finch Vault.exe", "cef", "CEF.md", "changes.txt"})
            return [n for n in names if n not in packaged]
        shutil.copytree(source, stage, symlinks=True, ignore=ignore)
        if MAC:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
                prepared = Path(scratch) / "Data"
                copy_data(data, prepared)
                prepared.rename(dest)
                try:
                    stage.rename(target)
                except OSError:
                    dest.rename(prepared)
                    raise
        else:
            if CEF_BUNDLE:
                import subprocess
                try:
                    prepare_cef(stage / "cef")
                except subprocess.SubprocessError as exc:
                    raise ValueError("Could not prepare the installed sandbox runtime.") from exc
            copy_data(data, stage / "Finch Data")
            stage.rename(target)


def shortcut(target):
    if WIN:
        menu = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.ApplicationsLocation))
        menu.mkdir(parents=True, exist_ok=True)
        vault = target / "Finch Vault.exe"
        vault_link = menu / "Finch Vault.lnk"
        if CEF_BUNDLE and vault.is_file() and not vault_link.exists():
            QFile.link(str(vault), str(vault_link))
        link = menu / ("Finch CEF.lnk" if CEF_BUNDLE else "Finch.lnk")
        return not link.exists() and QFile.link(str(target / "Finch.exe"), str(link))
    if not MAC:
        menu = Path(os.getenv("XDG_DATA_HOME") or Path.home()/".local/share") / "applications"
        menu.mkdir(parents=True, exist_ok=True)
        with (menu / "org.finchbrowser.desktop").open("x", encoding="utf8") as f:
            f.write(f'[Desktop Entry]\nName=Finch\nType=Application\nExec="{target}/Finch"\nIcon={target}/Finch.png\nCategories=Network;WebBrowser;\n')
    return True


def convert(parent=None):
    source, target, data = paths()
    try:
        install(source, target, data)
    except (OSError, ValueError) as error:
        QMessageBox.warning(parent, "Could not install Finch", str(error))
        return False
    try:
        linked = shortcut(target)
    except OSError:
        linked = False
    cmd = "/usr/bin/open" if MAC else str(target / ("Finch.exe" if WIN else "Finch"))
    args = ["-n", str(target)] if MAC else []
    started = QProcess.startDetached(cmd, args, str(target.parent))[0]
    note = "Your portable copy stays separate."
    if not linked:
        note += " No shortcut was added."
    if not started:
        note += " Open the installed copy manually."
    QMessageBox.information(parent, "Finch installed", f"{target}\n{note}")
    return True


def choose():
    source, target, portable = paths()
    if source.resolve() == target.resolve():
        return installed_data(target), False
    box = QMessageBox()
    box.setWindowTitle("Finch CEF" if CEF_BUNDLE else "Finch")
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText("How would you like to run Finch?")
    box.setInformativeText(f"Portable data\n{portable}\n\nInstall for this user\n{target}\n\nInstallation copies saved preferences, custom lists and saved Feathers. The portable copy stays intact.")
    run = box.addButton("Run portable", QMessageBox.ButtonRole.AcceptRole)
    local = box.addButton("Install locally", QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(run)
    box.exec()
    if box.clickedButton() == local:
        convert()
        return None
    if box.clickedButton() == run:
        return portable, True
    return None


def prepare_cef(engine):
    """Apply CEF's Windows LPAC runtime ACL to engine files only."""
    import ctypes
    import subprocess
    if not engine.is_dir() or engine.is_symlink() or engine.is_junction():
        raise ValueError("Expected a local CEF runtime directory.")
    system = ctypes.create_unicode_buffer(32768)
    if not ctypes.windll.kernel32.GetSystemDirectoryW(system, len(system)):
        raise ctypes.WinError()
    subprocess.run([Path(system.value) / "icacls.exe", engine, "/grant", "*S-1-15-2-2:(OI)(CI)(RX)"],
                   check=True, timeout=45, creationflags=subprocess.CREATE_NO_WINDOW,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def initialize(data):
    if CEF_BUNDLE and (data.is_symlink() or data.is_junction()):
        raise ValueError("Choose a local data folder without links.")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    if CEF_BUNDLE and any((data / name).is_symlink() for name in DATA_FILES):
        raise ValueError("Linked profile files are unsupported.")
    for name in CUSTOM:
        path = data / name
        if not path.exists():
            with path.open("xb") as out:
                out.write((ROOT / name).read_bytes())
