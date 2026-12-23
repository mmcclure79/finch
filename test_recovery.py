from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from PyQt6.QtCore import QSettings
from finch import QApplication, Browser
from identity import unlock, QMessageBox

app = QApplication(["test"])
with TemporaryDirectory() as d:
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, d)
    window = Browser()
    window.show()
    i = window.identity
    password = "temporary recovery password"
    def start():
        with patch("identity.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes), \
             patch("identity.QFileDialog.getExistingDirectory", return_value=d), \
             patch("identity.QInputDialog.getText", return_value=(password, True)), \
             patch("identity.QMessageBox.information"):
            i.recovery_option()
    assert not i.recovery and not i.reminders
    start()
    path = i.recovery.path
    first = path.read_bytes()
    url = "https://book.example/"
    i.toggle(url)
    i.apply(dict(tabs=[], bookmarks=[], block=["block.example"], allow=["allow.example"]))
    latest = path.read_bytes()
    assert latest != first and url.encode() not in latest
    data = unlock(latest, password)
    assert data["bookmarks"] == [url] and not data["tabs"]
    assert "block.example" in data["block"] and "allow.example" in data["allow"]
    assert not i.due
    with patch("identity.save", side_effect=OSError("full")), patch("identity.QMessageBox.warning") as warn:
        i.toggle(url)
        assert warn.called and not i.recovery and path.read_bytes() == latest
    start()
    assert i.recovery.path != path
    i.recovery_option()
    assert not i.recovery and path.read_bytes() == latest
    i.set_reminders(True)
    i.toggle(url)
    window.guard.rules.allow.add("another.example")
    i.changed()
    assert i.due
    i.set_reminders(False)
    assert not i.due and window.close()
print("PASS")
