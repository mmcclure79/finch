"""Check the diagnostic dialog, cancellation and isolation from the open tab."""
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QToolBar
from PyQt6.QtWebEngineCore import QWebEngineSettings
from finch import QApplication, Browser
from media_check import PlaybackCheck

app = QApplication(["test"])
browser = Browser()
browser.show()
assert all(action.text() != "Playback"
           for bar in browser.findChildren(QToolBar) for action in bar.actions())
tab = browser.tabs.currentWidget()
attr = QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture
before = tab.settings().testAttribute(attr)
for cancel in (True, False):
    dialog = PlaybackCheck(browser)
    dialog.show()
    if cancel:
        QTest.qWait(100)
        dialog.reject()
    else:
        for _ in range(165):
            if dialog.results:
                break
            QTest.qWait(100)
        assert dialog.results and len(dialog.results) == 4 and dialog.results[0] == "Passed", dialog.results
        assert all(value in ("Passed", "Unsupported") for value in dialog.results)
        print(dialog.results)
        dialog.accept()
    dialog.deleteLater()
    QTest.qWait(100)
assert browser.tabs.count() == 1 and browser.tabs.currentWidget() is tab
assert tab.settings().testAttribute(attr) == before
assert browser.profile.isOffTheRecord()
print("PASS")
