"""Exercise Chromium fullscreen with a user click on a playing local video."""
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest, QSignalSpy
from finch import QApplication, Browser
from media_samples import MP4


def wait_for(condition):
    for _ in range(100):
        QTest.qWait(50)
        if condition():
            return
    raise AssertionError("Fullscreen transition timed out")


app = QApplication(["test"])
browser = Browser()
browser.show()
browser.activateWindow()
view = browser.tabs.currentWidget()
loaded = QSignalSpy(view.loadFinished)
view.setHtml(f"""<style>video {{position:fixed; inset:0; width:100%; height:100%}}</style>
<video loop muted onclick="this.play(); this.requestFullscreen()"
src="data:video/mp4;base64,{MP4}"></video>""")
assert loaded.wait(5000) and loaded[0][0]
wait_for(browser.isActiveWindow)
for mode in ("escape", "page", "tab"):
    if mode == "page":
        browser.showMaximized()
        QTest.qWait(400)
    maximized = browser.isMaximized()
    pane = view.rect().translated(view.mapTo(browser.tabs, view.rect().topLeft()))
    expected = browser.tabs.rect()
    expected.setTop(browser.tabs.tabBar().geometry().bottom() + 1)
    assert pane == expected, (pane, expected)
    view.setFocus()
    QTest.mouseClick(view.focusProxy(), Qt.MouseButton.LeftButton)
    wait_for(browser.isFullScreen)
    assert not browser.toolbar.isVisible() and not browser.tabs.tabBar().isVisible()
    QTest.qWait(600)
    screen = browser.screen().geometry()
    viewport = view.rect().translated(view.mapToGlobal(view.rect().topLeft()))
    assert viewport == screen, (viewport, screen)
    result = []
    view.page().runJavaScript("document.fullscreenElement === document.querySelector('video') "
                              "&& document.fullscreenElement.getVideoPlaybackQuality().totalVideoFrames > 0",
                              result.append)
    wait_for(lambda: result)
    assert result == [True], result
    if mode == "escape":
        QTest.keyClick(view.focusProxy(), Qt.Key.Key_Escape)
    elif mode == "page":
        view.page().runJavaScript("document.exitFullscreen()")
    else:
        browser.new_tab()
    wait_for(lambda: not browser.isFullScreen() and browser.toolbar.isVisible())
    assert browser.tabs.tabBar().isVisible() and browser.isMaximized() == maximized
    result.clear()
    view.page().runJavaScript("!document.fullscreenElement", result.append)
    wait_for(lambda: result)
    assert result == [True], result
    print(mode, "PASS")
