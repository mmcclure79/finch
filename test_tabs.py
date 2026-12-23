from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QTabBar
from PyQt6.QtCore import Qt
from finch import Browser, QApplication

app = QApplication(["test"])
browser = Browser()
browser.show()
browser.activateWindow()
QTest.qWait(150)
tabs = browser.tabs
first = tabs.currentWidget()
browser.new_tab()
browser.close_tab(1)
assert tabs.count() == 1 and tabs.currentWidget() is first
first.setHtml("<p>Test page</p>")
QTest.qWait(300)
for action in ("button", "shortcut"):
    old = tabs.currentWidget()
    if action == "button":
        button = next(tabs.tabBar().tabButton(0, side) for side in QTabBar.ButtonPosition
                      if tabs.tabBar().tabButton(0, side))
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    else:
        QTest.keyClick(browser.address, Qt.Key.Key_W, Qt.KeyboardModifier.ControlModifier)
    QTest.qWait(100)
    assert browser.isVisible() and tabs.count() == 1
    assert tabs.currentWidget() is not old and tabs.currentWidget().welcome.isVisible()
    assert not browser.address.text() and browser.address.hasFocus()
browser.close()
assert not browser.isVisible()
print("PASS")
