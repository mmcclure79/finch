from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from finch import Browser, QApplication
import deployment as d

app = QApplication(["test"])
with TemporaryDirectory() as folder:
    root = Path(folder)
    source = root / "USB drive" / "Finch"
    target = root / "Local install" / "Finch"
    data = source / "Finch Data"
    d.initialize(data)
    (source / "Finch").write_text("test")
    (source / "unrelated.txt").write_text("private")
    (data / "domains.txt").write_text("custom.example\n")
    (data / "allow.txt").write_text("allowed.example\n")
    (data / "filters.txt").write_text("||track.example^\n")
    one = Browser(data,True)
    one.identity.set_reminders(True)
    one.identity.toggle("https://book.example/")
    with patch("identity.QInputDialog.getText",return_value=("a test secret phrase", True)), \
         patch("identity.QMessageBox.information"),patch.object(one.identity,"choose",side_effect=lambda x,y:x):
        assert one.identity.transfer(False,True)
        d.install(source,target,data)
        local=d.installed_data(target)
        assert not (target/"unrelated.txt").exists()
        for name in d.DATA_FILES:
            assert (data/name).read_bytes()==(local/name).read_bytes()
        two=Browser(local)
        assert two.identity.reminders and two.profile.isOffTheRecord()
        assert two.guard.rules.block=={"custom.example"}
        assert two.guard.rules.allow=={"allowed.example"}
        with patch.object(two.identity,"choose",side_effect=lambda x,y:x):
            two.identity.transfer(True,True)
        assert two.identity.bookmarks==one.identity.bookmarks
        two.identity.set_reminders(False)
        one.identity.settings.sync()
        assert one.identity.settings.value("multiComputerReminders",type=bool)
        try:
            d.install(source,target,data)
        except ValueError:
            pass
        else:
            raise AssertionError
    print("PASS")
