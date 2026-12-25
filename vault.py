"""On-demand web vault. No credential API, shared cookies or injected autofill."""
from PyQt6.QtCore import QTimer, QUrl, Qt, QObject
from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout, QPushButton, QMessageBox
from rules import CEF_BUNDLE

if CEF_BUNDLE:
    QWebEnginePage = object
else:
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineScript
    from PyQt6.QtWebEngineWidgets import QWebEngineView

VAULT = "https://vault.bitwarden.com/"
FIELD = """Array.from(document.querySelectorAll('input[type=password]')).some(
    e => !e.disabled && !e.readOnly && e.getClientRects().length > 0 &&
         getComputedStyle(e).visibility === 'visible')"""


def eligible(url):
    return url.scheme() == "https" and bool(url.host()) and not url.userInfo()


class VaultPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, kind, main):
        return not main or (eligible(url) and url.host() == "vault.bitwarden.com"
                            and url.port(443) == 443)

    def createWindow(self, kind):
        return None


class Session(QDialog):
    def __init__(self, browser, owner):
        super().__init__(browser)
        self.setWindowTitle("Bitwarden · vault.bitwarden.com")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(930, 690)
        layout = QVBoxLayout(self)
        label = QLabel(f"Requested by {bytes(owner.url().toEncoded()).decode().split('/')[2]}   ·   "
                       "Closes after a clipboard change or 3 minutes. Clear your clipboard after pasting.")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        layout.addWidget(label)
        self.web = self.create_web(browser)
        layout.addWidget(self.web)
        end = QPushButton("Close vault")
        end.clicked.connect(self.reject)
        layout.addWidget(end)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.reject)
        self.timer.start(180000)
        owner.loadStarted.connect(self.reject)
        owner.urlChanged.connect(self.reject)
        browser.tabs.currentChanged.connect(self.reject)
        QApplication.clipboard().dataChanged.connect(self.reject, Qt.ConnectionType.QueuedConnection)

    def create_web(self, browser):
        web = QWebEngineView(self)
        # Destroy the page before releasing its independent, memory-only profile.
        self.profile = QWebEngineProfile(browser)
        self.profile.setUrlRequestInterceptor(browser.guard)
        page = VaultPage(self.profile, web)
        page.destroyed.connect(self.profile.deleteLater)
        web.setPage(page)
        return web


class Vault(QObject):
    session_type = Session

    def __init__(self, browser):
        super().__init__(browser)
        self.browser = browser
        self.session = None
        self.generation = 0
        browser.tabs.currentChanged.connect(self.invalidate)

    def invalidate(self):
        self.generation += 1

    def request(self):
        if self.session:
            return
        view = self.browser.tabs.currentWidget()
        url = view.url()
        if not eligible(url):
            self.unavailable()
            return
        self.invalidate()
        token = self.generation
        self.check_field(view, lambda found: self.checked(token, view, url, found))

    def check_field(self, view, callback):
        view.page().runJavaScript(FIELD, QWebEngineScript.ScriptWorldId.ApplicationWorld.value, callback)

    def unavailable(self):
        QMessageBox.information(self.browser, "Passwords",
            "Open an HTTPS page with a visible password field, then select Passwords. "
            "Fields inside frames are unsupported.")

    def checked(self, token, view, url, found):
        if token != self.generation or view is not self.browser.tabs.currentWidget() or view.url() != url:
            return
        if found is not True:
            self.unavailable()
            return
        self.open_session(view)

    def open_session(self, view):
        self.session = self.session_type(self.browser, view)
        self.session.finished.connect(self.ended)
        self.session.open()
        self.session.web.setUrl(QUrl(VAULT))

    def ended(self):
        self.session = None
