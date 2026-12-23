from finch import Browser, QApplication
from vault import Session, FIELD, eligible, QUrl, QWebEngineScript
from PyQt6.QtTest import QTest
from PyQt6 import sip
app = QApplication(["test"])
browser = Browser()
browser.show()
assert browser.profile.isOffTheRecord() and browser.vault.session is None
assert not eligible(QUrl("http://example.org"))
for reason in ("cancel", "timeout", "tab", "navigate", "copy"):
    owner = browser.tabs.currentWidget()
    from PyQt6.QtTest import QSignalSpy
    loaded = QSignalSpy(owner.loadFinished)
    owner.setHtml('<input type=password>', QUrl("https://login.example/"))
    assert len(loaded) or loaded.wait(5000)
    results = []
    owner.page().runJavaScript(FIELD, QWebEngineScript.ScriptWorldId.ApplicationWorld.value, results.append)
    for _ in range(100):
        if results:
            break
        QTest.qWait(25)
    assert results == [True]
    session = Session(browser, owner)
    session.open()
    profile = session.profile
    assert profile.isOffTheRecord() and profile != browser.profile
    assert not session.web.page().acceptNavigationRequest(QUrl("https://vault.bitwarden.com.example/"), None, True)
    if reason == "cancel": session.reject()
    if reason == "timeout": session.timer.start(1)
    if reason == "tab": browser.new_tab()
    if reason == "navigate": owner.setHtml("done")
    if reason == "copy": app.clipboard().setText("test marker")
    QTest.qWait(150)
    assert sip.isdeleted(profile), reason
import vault
vault.VAULT = "about:blank"  # No external connections in the test
owner.setHtml("<input type=password>", QUrl("https://login.example/"))
QTest.qWait(350)
browser.vault.request()
QTest.qWait(250)
assert browser.vault.session is not None
browser.close_tab(browser.tabs.currentIndex())
QTest.qWait(100)
assert browser.vault.session is None
print("PASS")
