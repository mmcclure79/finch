from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtTest import QTest, QSignalSpy
from finch import QApplication, Browser
app = QApplication(["test"])
w = Browser()
w.show()
w.activateWindow()
QTest.qWait(150)
v = w.tabs.currentWidget()
assert w.star.text() == "☆"
spy = QSignalSpy(v.loadFinished)
v.setHtml("<title>Bookmark test</title>", QUrl("https://books.example/read?token=private#position"))
assert spy or spy.wait(5000)
QTest.mouseClick(w.star, Qt.MouseButton.LeftButton)
assert w.identity.bookmarks == ["https://books.example/read"], w.identity.bookmarks
assert w.star.text() == "★"
w.list_bookmarks()
def check_menu_colors():
    for menu in (w.saved_menu, w.identity.menu):
        menu.ensurePolished()
    assert w.saved_menu.palette() == w.identity.menu.palette()

check_menu_colors()
assert any(a.text() == w.identity.bookmarks[0] for a in w.saved_menu.actions())
w.new_tab()
check_menu_colors()
assert w.star.text() == "☆"
w.close_tab(1)
assert w.star.text() == "★"
w.address.setFocus()
QTest.keyClick(w.address, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
assert not w.identity.bookmarks and w.star.text() == "☆"
QTest.keyClick(w.address, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
assert w.star.text() == "★"
print("PASS")
