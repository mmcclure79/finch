from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
import deployment as d

app = QApplication(["test"])
def click(title):
    box = app.activeModalWidget()
    next(b for b in box.buttons() if b.text().replace("&","") == title).click()
with TemporaryDirectory() as folder:
    root = Path(folder)
    source, target, data = root/"portable", root/"local", root/"data"
    with patch.object(d, "paths", return_value=(source,target,data)), patch.object(d,"convert") as install:
        QTimer.singleShot(100,lambda:click("Run portable"))
        assert d.choose() == (data,True)
        QTimer.singleShot(100,lambda:click("Cancel"))
        assert d.choose() is None and not install.called
        QTimer.singleShot(100,lambda:click("Install locally"))
        assert d.choose() is None
        install.assert_called_once()
    with patch.object(d, "paths", return_value=(target,target,data)):
        assert d.choose() == (d.installed_data(target),False)
print("PASS")
