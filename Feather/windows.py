"""Per-user icon only. Never register an executable or take over another handler."""
import ctypes
import os
from pathlib import Path
import shutil
import sys
import winreg as reg

root = reg.HKEY_CURRENT_USER
base = "Software\\Classes\\"
kind = "FinchBrowser.Feather"
icon = Path(os.environ["LOCALAPPDATA"]) / "FinchBrowser" / "Feather.ico"

def read(key, hive=root, prefix=base):
    try:
        with reg.OpenKey(hive, prefix + key) as handle:
            return reg.QueryValueEx(handle, "")[0]
    except FileNotFoundError:
        return None

def write(key, value):
    with reg.CreateKey(root, base + key) as handle:
        reg.SetValueEx(handle, "", 0, reg.REG_SZ, value)

location = f'"{icon}",0'
if sys.argv[1:] == ["install"]:
    if read(".finch", reg.HKEY_CLASSES_ROOT, "") not in (None, "", kind):
        sys.exit("Another application already owns .finch. No changes made.")
    icon.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("Feather.ico"), icon)
    write(kind, "Finch Feather")
    write(kind + r"\DefaultIcon", location)
    write(".finch", kind)
elif sys.argv[1:] == ["remove"]:
    for key, expected in [(".finch", kind), (kind + r"\DefaultIcon", location), (kind, "Finch Feather")]:
        if read(key) == expected:
            with reg.OpenKey(root, base + key, 0, reg.KEY_READ | reg.KEY_SET_VALUE) as handle:
                reg.DeleteValue(handle, "")
                empty = reg.QueryInfoKey(handle)[:2] == (0, 0)
            if empty:
                reg.DeleteKey(root, base + key)
    if icon.exists() and icon.read_bytes() == Path(__file__).with_name("Feather.ico").read_bytes():
        icon.unlink()
else:
    sys.exit("Use install or remove.")
ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
print("Finch Feather icon settings updated.")
