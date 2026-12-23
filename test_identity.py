from tempfile import TemporaryDirectory
from identity import *
from finch import Browser, QApplication
from PyQt6.QtTest import QTest

url = "https://example.org/path"
assert clean(url + "?code=private#token") == url
for forbidden in ("file:///tmp/a", "javascript:alert(0)", "https://user:pass@example.org", "data:,html"):
    assert not clean(forbidden)
data = dict(bookmarks=[url], tabs=[url], block=["example.net"], allow=["safe.example.net"])
secret = "Example passphrase café"
with TemporaryDirectory() as folder:
    path = Path(folder)/"transfer.finch"
    blob = seal(data, secret)
    save(path, blob)
    assert seal(data, secret) != blob and url.encode() not in blob
    assert unlock(path.read_bytes(), unicodedata.normalize("NFD", secret)) == dict(data, tabs=[])
    for bad, key in ((blob, "wrong"), (blob[:-1],secret), (blob[:30]+bytes([blob[30]^1])+blob[31:],secret)):
        try:
            unlock(bad,key)
        except ValueError:
            continue
        raise AssertionError
app = QApplication(["test"])
browser = Browser()
browser.show()
identity = browser.identity
identity.refresh()
def accept():
    dialog = QApplication.activeModalWidget()
    dialog.accept()
from PyQt6.QtCore import QTimer
QTimer.singleShot(50,accept)
selected = identity.choose(data,True)
assert not selected["tabs"] and not selected["allow"]
identity.apply(selected)
identity.apply(selected)
identity.refresh()
assert identity.bookmarks == [url] and "example.net" in browser.guard.rules.block
assert browser.tabs.count()==1 and browser.profile.isOffTheRecord()
print("PASS")
