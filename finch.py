from identity import Identity, clean
from vault import Vault
import sys
import json
from urllib.parse import quote_plus
from PyQt6.QtCore import QUrl, pyqtSignal
from PyQt6.QtGui import QShortcut, QKeySequence
from PyQt6.QtWidgets import (QApplication, QMainWindow, QTabWidget, QToolBar,
                             QLineEdit, QPushButton, QMessageBox)
from rules import Rules, ROOT, CEF_BUNDLE
from PyQt6.QtWidgets import QLabel, QMenu, QToolButton
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QTimer
if CEF_BUNDLE:
    # Only the widget shell is used by the frozen CEF application.
    QWebEngineUrlRequestInterceptor = QWebEngineView = object
else:
    from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineScript, QWebEngineSettings,
                                       QWebEngineUrlRequestInterceptor, QWebEngineProfile)
    from PyQt6.QtWebEngineWidgets import QWebEngineView


def protections(profile):
    profile.settings().setAttribute(
        QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)

TYPES = {"MainFrame":"document", "SubFrame":"subdocument", "Xhr":"xmlhttprequest",
         "Favicon":"image", "Worker":"script", "SharedWorker":"script",
         "ServiceWorker":"script", "Image":"image", "Stylesheet":"stylesheet",
         "Script":"script", "FontResource":"font", "Media":"media", "Ping":"ping",
         "WebSocket":"websocket", "Object":"object"}


def encoded(url):
    return bytes(url.toEncoded()).decode("ascii")


class Filter(QWebEngineUrlRequestInterceptor):
    hit = pyqtSignal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.rules = Rules(profile=parent.data_dir)

    def interceptRequest(self, request):
        host = request.requestUrl().host(QUrl.ComponentFormattingOption.EncodeUnicode)
        resource = request.resourceType().name.removeprefix("ResourceType")
        url = request.requestUrl()
        source = request.firstPartyUrl()
        if source.isEmpty():
            source = request.initiator()
        if host and self.rules.blocked(host, encoded(url), encoded(source),
                                       TYPES.get(resource, "other")):
            request.block(True)
            self.hit.emit(host)


def destination(value):
    value = value.strip()
    if not value:
        return QUrl("about:blank")
    if not any(c.isspace() for c in value):
        first = value.split("/")[0]
        if value.lower().startswith(("http://", "https://")):
            url = QUrl(value)
        elif first.split(":")[0] == "localhost" or first.startswith("[::1]"):
            url = QUrl("http://" + value)
        elif "." in first:
            url = QUrl("https://" + value)
        else:
            url = QUrl()
        if url.isValid() and url.host() and not url.userInfo():
            return url
    return QUrl("https://duckduckgo.com/?q=" + quote_plus(value))


class View(QWebEngineView):
    def childEvent(self, event):
        super().childEvent(event)
        if event.added() and hasattr(self, "welcome"):
            QTimer.singleShot(0, self.welcome.raise_)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "welcome"):
            self.welcome.setGeometry(self.rect())
            self.welcome.raise_()


    def popup(self, request):
        target = request.requestedUrl()
        browser = self.window()
        if (not request.isUserInitiated() or
                browser.guard.rules.blocked(target.host(), encoded(target),
                                            encoded(self.url()), "popup")):
            browser.record(target.host() or "Popup")
            return
        request.openIn(browser.new_tab().page())

    def cosmetics(self, ok):
        if not ok or self.url().scheme() not in ("http", "https"):
            return
        selectors = self.window().guard.rules.selectors(encoded(self.url()))
        code = """
        (() => {
          const style = document.createElement('style');
          style.textContent = (%s).filter(s => !/[{}]/.test(s))
              .map(s => s + '{display:none!important}').join('\\n');
          document.documentElement.appendChild(style);
        })()
        """ % json.dumps(selectors)
        self.page().runJavaScript(code, QWebEngineScript.ScriptWorldId.ApplicationWorld.value)


class Browser(QMainWindow):
    def setup_engine(self):
        self.profile = QWebEngineProfile.defaultProfile()
        protections(self.profile)
        self.guard = Filter(self)
        self.profile.setUrlRequestInterceptor(self.guard)

    vault_type = Vault
    version_label = "v0.8.0-dev.3"

    def __init__(self, data_dir=None, portable=False):
        super().__init__()
        self.data_dir = data_dir
        self.portable = portable
        self.setWindowTitle("Finch  ·  Private browsing")
        self.logo = QIcon(str(ROOT / "Finch.png"))
        self.setWindowIcon(self.logo)
        self.resize(1120, 760)
        self.setup_engine()
        self.guard.hit.connect(self.record)
        self.count = 0
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.sync)
        self.setCentralWidget(self.tabs)
        self.fullscreen_view = None
        self.escape = QShortcut(QKeySequence("Esc"), self, activated=self.exit_fullscreen)
        self.escape.setEnabled(False)
        self.fullscreen_hint = QLabel(self)
        self.fullscreen_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.fullscreen_hint.setStyleSheet("background:#162c30;color:white;padding:10px")
        self.fullscreen_hint.hide()
        self.hint_timer = QTimer(self, singleShot=True)
        self.hint_timer.timeout.connect(self.fullscreen_hint.hide)
        bar = self.toolbar = QToolBar()
        brand = QLabel()
        brand.setPixmap(self.logo.pixmap(36, 36))
        brand.setToolTip("Finch · Private browsing")
        bar.addWidget(brand)
        wordmark = QLabel("Finch")
        wordmark.setStyleSheet("color:#fff1ce;font-size:19px;font-weight:700;padding:0 12px 0 4px")
        bar.addWidget(wordmark)
        bar.setMovable(False)
        self.addToolBar(bar)
        for label, method, key in [('←','back','Alt+Left'), ('→','forward','Alt+Right'),
                                   ('↻','reload','Ctrl+R'), ('＋','new_tab','Ctrl+T')]:
            action = bar.addAction(label)
            action.setToolTip(method.replace('_',' ').title())
            action.setShortcut(key)
            action.triggered.connect(lambda checked, m=method:
                self.new_tab() if m == 'new_tab' else getattr(self.tabs.currentWidget(), m)())
        self.address = QLineEdit()
        self.address.setPlaceholderText("Search DuckDuckGo or enter a web address")
        self.address.returnPressed.connect(self.navigate)
        bar.addWidget(self.address)
        identity = QPushButton("Identity")
        self.identity = Identity(self, identity)
        self.star = QToolButton()
        self.star.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.saved_menu = QMenu(self.star)
        self.saved_menu.aboutToShow.connect(self.list_bookmarks)
        self.star.setMenu(self.saved_menu)
        self.star.clicked.connect(self.toggle_bookmark)
        bar.addWidget(self.star)
        QShortcut(QKeySequence("Ctrl+D"),
                  self, activated=self.toggle_bookmark)
        bar.addWidget(identity)
        reminder = self.statusBar()
        reminder.setSizeGripEnabled(False)
        self.feather_note = QLabel()
        reminder.addWidget(self.feather_note, 1)
        export = QPushButton("Export Feather…")
        export.clicked.connect(lambda: self.identity.transfer(False))
        dismiss = QPushButton("Dismiss for session")
        dismiss.clicked.connect(self.identity.dismiss)
        reminder.addPermanentWidget(export)
        reminder.addPermanentWidget(dismiss)
        reminder.hide()
        self.vault = self.vault_type(self)
        passwords = QPushButton("Passwords")
        passwords.setToolTip("Open Finch Vault for this site" if self.vault_type is not Vault else "Open the password manager for this tab")
        passwords.clicked.connect(self.vault.request)
        bar.addWidget(passwords)
        self.badge = QPushButton(f"0 blocked · {self.version_label}")
        self.badge.clicked.connect(self.details)
        bar.addWidget(self.badge)
        self.setStyleSheet("""
            QMainWindow,QToolBar,QTabBar {background:#162c30; border:0}
            QToolBar {padding:7px}
            QToolButton,QTabBar::tab {color:#e3f3ef; padding:9px; background:#162c30}
            QToolButton {font-size:19px}
            QToolButton:hover,QTabBar::tab:selected {background:#335458}
            QLineEdit,QPushButton {padding:9px; border:0; border-radius:12px;
                background:#f2f7f6; color:#123437; margin:0 5px}
            QPushButton {background:#98edc4; font-weight:bold}
        """)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.focus_address)
        QShortcut(QKeySequence("Ctrl+W"), self, activated=lambda: self.close_tab(self.tabs.currentIndex()))
        self.new_tab()

    def focus_address(self):
        self.exit_fullscreen()
        self.address.setFocus()
        self.address.selectAll()

    def navigate(self):
        view = self.tabs.currentWidget()
        view.setFocus()
        view.setUrl(destination(self.address.text()))

    def fullscreen_request(self, view, request):
        if not request.toggleOn():
            request.accept()
            self.restore_browser(view)
            return
        if view is not self.tabs.currentWidget() or not self.isActiveWindow() or self.fullscreen_view:
            request.reject()
            return
        self.fullscreen_view = view
        self.previous_state = self.windowState()
        self.hidden_controls = [w for w in (self.toolbar, self.tabs.tabBar(), self.statusBar())
                                if w.isVisible()]
        request.accept()
        for widget in self.hidden_controls:
            widget.hide()
        self.escape.setEnabled(True)
        self.showFullScreen()
        view.setFocus()
        hint = self.fullscreen_hint
        hint.setText(f"{request.origin().host() or 'Finch'} · Press Esc to exit fullscreen")
        hint.adjustSize()
        hint.move(max(0, (self.width() - hint.width()) // 2), 24)
        hint.show()
        hint.raise_()
        self.hint_timer.start(3000)

    def restore_browser(self, view):
        if view is not self.fullscreen_view:
            return
        self.fullscreen_view = None
        self.escape.setEnabled(False)
        self.fullscreen_hint.hide()
        self.setWindowState(self.previous_state)
        for widget in self.hidden_controls:
            widget.show()

    def exit_fullscreen(self):
        view = self.fullscreen_view
        if view is not None:
            self.leave_video(view)
            self.restore_browser(view)

    def leave_video(self, view):
        view.page().triggerAction(QWebEnginePage.WebAction.ExitFullScreen)

    def create_view(self):
        view = View(self)
        view.settings().setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)
        view.page().fullScreenRequested.connect(lambda request: self.fullscreen_request(view, request))
        view.loadStarted.connect(lambda: self.exit_fullscreen() if view is self.fullscreen_view else None)
        view.renderProcessTerminated.connect(lambda *_: self.restore_browser(view))
        view.page().newWindowRequested.connect(view.popup)
        view.loadFinished.connect(view.cosmetics)
        return view

    def new_tab(self):
        view = self.create_view()
        view.loadStarted.connect(self.vault.invalidate)
        self.tabs.addTab(view, self.logo, "New tab")
        view.welcome = QLabel(view)
        view.welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        view.welcome.setStyleSheet("background:#f2f7f6;color:#113638")
        view.welcome.setText(
            f'<img src="{(ROOT / "Finch.png").as_posix()}" width="112" height="112">'
            '<p style="font-size:42px;font-weight:700">Finch</p>'
            '<p style="font-size:15px;color:#41716b">One Finch. One security model. Any supported operating system.</p>')
        view.welcome.setGeometry(view.rect())
        view.welcome.show()
        view.welcome.raise_()
        view.loadStarted.connect(view.welcome.hide)
        QTimer.singleShot(0, view.welcome.raise_)
        self.tabs.setCurrentWidget(view)
        view.urlChanged.connect(lambda: self.sync() if self.tabs.currentWidget() is view else None)
        view.titleChanged.connect(lambda title: self.tabs.setTabText(
            self.tabs.indexOf(view), title[:30].replace('&','&&') or "New tab"))
        self.focus_address()
        return view

    def closeEvent(self, event):
        if not self.identity.confirm_exit():
            event.ignore()
            return
        self.identity.recovery = None
        super().closeEvent(event)

    def close_tab(self, index):
        if index == self.tabs.currentIndex() and self.vault.session:
            self.vault.session.reject()
        view = self.tabs.widget(index)
        self.tabs.removeTab(index)
        self.dispose_view(view)
        if not self.tabs.count():
            self.new_tab()

    def dispose_view(self, view):
        view.deleteLater()

    def toggle_bookmark(self):
        view = self.tabs.currentWidget()
        url = clean(view.url()) if view else ""
        if url:
            self.identity.toggle(url)

    def update_star(self):
        view = self.tabs.currentWidget()
        url = clean(view.url()) if view else ""
        saved = url in self.identity.bookmarks
        self.star.setText("★" if saved else "☆")
        color = "#ffce55" if saved else "#fff1ce"
        self.star.setStyleSheet(f"QToolButton {{ color: {color} }}")
        label = "Remove bookmark" if saved else "Bookmark this page"
        if not url:
            label = "Open a web page to bookmark it"
        self.star.setAccessibleName(label)
        self.star.setToolTip(label + " (" + QKeySequence("Ctrl+D").toString(
            QKeySequence.SequenceFormat.NativeText) + ") · Arrow for bookmarks")

    def list_bookmarks(self):
        menu = self.saved_menu
        menu.clear()
        menu.addAction("Bookmarks · This session").setEnabled(False)
        for url in self.identity.bookmarks:
            action = menu.addAction(url[:90].replace("&", "&&"),
                lambda checked=False, link=url: self.new_tab().setUrl(QUrl(link)))
            action.setToolTip(url)
        if not self.identity.bookmarks:
            menu.addAction("Select ☆ on a page to add it").setEnabled(False)
        elif self.data_dir:
            menu.addSeparator()
            menu.addAction("Save startup Feather…", lambda: self.identity.transfer(False, True))

    def sync(self):
        view = self.tabs.currentWidget()
        if self.fullscreen_view is not view:
            self.exit_fullscreen()
        if view:
            self.address.setText(view.url().toString())
            self.update_star()

    def record(self, host):
        self.count += 1
        self.badge.setText(f"{self.count} blocked · {self.version_label}")
        self.badge.setToolTip("Last blocked domain · " + host)

    def create_rules(self):
        return Rules(profile=self.data_dir)

    def details(self):
        try:
            rules = self.create_rules()
        except (OSError, UnicodeError) as error:
            QMessageBox.warning(self, "Could not reload lists", str(error))
            return
        for key, values in self.identity.extra.items():
            getattr(rules, key).update(values)
        self.guard.rules = rules
        self.identity.changed()
        QMessageBox.information(self, "Finch · adblock-rust",
            f"EasyList + EasyPrivacy + filters.txt ({rules.lines:,} lines).\nReloaded {len(rules.block)} custom domains and {len(rules.allow)} exceptions.\n"
            "Edit domains.txt or allow.txt in the Finch Data folder and click this button to reload. "
            "Refresh open pages to apply changes.")


def main():
    """Default Windows source entry point. No silent fallback on a missing host."""
    if sys.platform == "win32" and "--qt" not in sys.argv[1:]:
        if sys.argv[1:] == ["--check-playback"]:
            from cef_trial import run
            return run("media", variant="codecs")
        from cef_desktop import main as start_cef
        return start_cef()
    return qt_main()


def qt_main():
    app = QApplication(sys.argv[:1])
    if [arg for arg in sys.argv[1:] if arg != "--qt"] == ["--check-playback"]:
        from media_check import run_check
        sys.exit(run_check(app))
    import deployment
    app.setWindowIcon(QIcon(str(ROOT / "Finch.png")))
    selection = deployment.choose()
    if not selection:
        return
    data, portable = selection
    try:
        deployment.initialize(data)
        window = Browser(data, portable)
    except (OSError, ValueError) as exc:
        QMessageBox.warning(None, "Finch could not open its data folder", str(exc))
        return
    window.show()
    if (data / "Startup.finch").is_file():
        QTimer.singleShot(0, lambda: window.identity.transfer(True, True))
    sys.exit(app.exec())


if __name__ == "__main__":
    sys.exit(main())
