from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from finch import QApplication, Browser
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QMessageBox

import os
config = TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = config.name
from PyQt6.QtCore import QSettings
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, config.name)
app = QApplication(["Finch"])
window = Browser()
window.show()
app.processEvents()
i = window.identity
for n in range(6):
    i.toggle(f"https://example.org/{n}")
assert not i.due

def export(file):
    with patch.object(i, "choose", return_value=i.snapshot()), \
            patch("identity.QInputDialog.getText", return_value=("example long secret", True)), \
            patch("identity.QFileDialog.getSaveFileName", return_value=(file, "")), \
            patch("identity.QMessageBox.information"):
        return i.transfer(False)

with TemporaryDirectory() as d:
    path = str(Path(d)/"test.finch")
    assert export(path)
    assert not i.reminders
    i.toggle("https://disabled.example/")
    window.guard.rules.allow.add("disabled.example")
    i.changed()
    assert not i.due and i.confirm_exit() and not window.statusBar().isVisible()
    i.set_reminders(True)
    for n in range(4):
        i.toggle(f"https://example.org/{n}")
    assert not i.due
    window.guard.rules.block.add("new.example")
    i.changed()
    assert i.due and window.statusBar().isVisible()
    i.toggle("https://example.org/0")
    assert not i.due
    window.guard.rules.allow.add("safe.example")
    i.changed()
    assert i.due
    QTimer.singleShot(0, lambda: app.activeModalWidget().reject())
    assert not window.close() and window.isVisible()
    with patch.object(i, "choose", return_value=None):
        QTimer.singleShot(0, lambda: next(b for b in app.activeModalWidget().buttons()
                                          if b.text().startswith("Export")).click())
        assert not window.close() and i.due
    with patch("identity.save", side_effect=OSError("full")), patch("identity.QMessageBox.warning"):
        assert not export(path) and i.due
    assert export(path) and not i.due
    i.apply(dict(bookmarks=[], tabs=[], allow=["second.example"], block=[]))
    assert i.due
    i.dismiss()
    assert not i.due and window.close()
print("PASS")
