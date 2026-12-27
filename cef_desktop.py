"""Windows CEF development browser using Finch's existing Qt Widgets shell."""
import itertools
import json
import queue
import struct
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

from PyQt6.QtCore import QObject, QTimer, QUrl, Qt, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

import deployment
from cef_trial import TYPES
from finch import Browser
from rules import ROOT, Rules, CEF_BUNDLE
from vault import Vault

HOST = ROOT / ("cef/FinchCEF.exe" if CEF_BUNDLE else "build/codecs/Release/FinchCEF.exe")
DATA = ROOT / "runtime/Finch Data"


# Applied alongside the user's filters on startup and reload. The search
# input on ext.to can trigger a different affiliate domain on each click.
SITE_FILTERS = r"""
*$popup,third-party,domain=ext.to
! Rotating loader endpoints. Match observed hosts on other sites only for
! third-party script, fetch, frame and popup traffic. Keep the naming
! heuristic restricted to ext.to, where new hosts rotate between sessions.
||iqnhfudzyligc.site^$third-party,script,xmlhttprequest,subdocument
||iqnhfudzyligc.site^$third-party,popup
||qulvebgvteimi.site^$third-party,script,xmlhttprequest,subdocument
||qulvebgvteimi.site^$third-party,popup
||ledqodgbcnrvc.site^$third-party,script,xmlhttprequest,subdocument
||ledqodgbcnrvc.site^$third-party,popup
||bqjngtezslave.space^$third-party,script,xmlhttprequest,subdocument
||bqjngtezslave.space^$third-party,popup
/^https:\/\/[a-z]{13}\.(site|space)\//$xmlhttprequest,third-party,domain=ext.to
||record.betonlineaffiliates.ag^$popup,third-party
||record.revenuenetwork.com^$popup,third-party
||iqnhfudzyligc.site^$domain=ext.to
||revenuenetwork.com^$domain=ext.to
||betonlineaffiliates.ag^$domain=ext.to
ext.to##a[href*="://iqnhfudzyligc.site/"]
ext.to##iframe[src*="://iqnhfudzyligc.site/"]
ext.to##a[href*="://record.revenuenetwork.com/"]
ext.to##a[href*="://record.betonlineaffiliates.ag/"]
"""


# A blocked creative can leave a countdown and a click-catching shell.
# Match only explicit ad labels, never click the site-provided control.
EXT_CLEANUP = r"""
;(()=>{
  if (location.hostname !== 'ext.to' || window !== window.top) return;
  const label = /^[×✕✖\s]*close\s+(?:this\s+)?ad(?:vertisement)?(?:\s*(?:in\s*)?[(\[]?\d+\s*(?:s|seconds?)?[)\]]?)?[×✕✖\s]*$/i;
  // The interstitial can insert either control last or change a timer
  // in place. Require both labels inside the same positioned overlay.
  const visit = /^go\s+to\s+website$/i;
  const skip = /^skip\s+ad(?:vertisement)?(?:\s*(?:in\s*)?[(\[]?\d+\s*(?:s|seconds?)?[)\]]?)?$/i;
  const protectedUI = 'main,article,form,input,nav,textarea,[contenteditable],dialog,[role="dialog"]';
  function hideInterstitial(e) {
    for (let p = e; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      if (p.matches(protectedUI) || p.querySelector(protectedUI)) break;
      if (!['fixed','absolute'].includes(getComputedStyle(p).position)) continue;
      const box = p.getBoundingClientRect();
      if (box.width < innerWidth * .8 || box.height < innerHeight * .8) continue;
      let hasVisit = false, hasSkip = false;
      for (const item of p.querySelectorAll('*')) {
        for (const text of [item.getAttribute('aria-label'), item.title, item.textContent]) {
          if (!text) continue;
          hasVisit ||= visit.test(text.trim());
          hasSkip ||= skip.test(text.trim());
        }
        if (hasVisit && hasSkip) {
          p.style.setProperty('display','none','important');
          return;
        }
      }
    }
  }
  function inspect(node) {
    let e = node.nodeType === 1 ? node : node.parentElement;
    if (!e || !e.isConnected || e.matches('html,body,input,select,textarea') || e.closest('form,nav,header,[contenteditable],textarea,script,style')) return;
    const texts = [e.getAttribute('aria-label'), e.title, e.childElementCount < 4 && e.textContent];
    if (texts.some(v => v && (skip.test(v.trim()) || visit.test(v.trim()))))
      return hideInterstitial(e);
    if (!texts.some(v => v && label.test(v))) return;
    let target = e.closest('button,a,[role="button"]') || e;
    if (target.querySelector('form,input,nav,main,article,textarea,[contenteditable]')) return;
    for (let p = target; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      if (p.matches('main,article,dialog,[role="dialog"]') ||
          p.querySelector('form,input,nav,main,article,textarea,[contenteditable]')) break;
      if (getComputedStyle(p).position === 'fixed' && label.test(p.textContent)) {
        target = p;
        break;
      }
    }
    if (!target.matches('html,body,main,article,dialog,[role="dialog"]'))
      target.style.setProperty('display','none','important');
  }
  function scan(node) {
    inspect(node);
    if (node.nodeType === 1)
      node.querySelectorAll('button,a,span,div,[role="button"],[aria-label],[title]').forEach(inspect);
  }
  new MutationObserver(records => {
    for (const r of records) {
      if (r.type === 'childList') r.addedNodes.forEach(scan);
      else inspect(r.target);
    }
  }).observe(document.documentElement,{subtree:true,childList:true,characterData:true,
                                      attributeFilter:['aria-label','title']});
  scan(document.body);
})();
"""


class Guard(QObject):
    hit = pyqtSignal(str)

    def __init__(self, browser):
        super().__init__(browser)
        self.rules = browser.create_rules()


class Bridge(QObject):
    """Serve CEF policy calls off the GUI thread, including during HWND changes."""
    event = pyqtSignal(int, str, str)
    failed = pyqtSignal()
    stopped = pyqtSignal()
    running = set()

    def __init__(self, guard, vault=False):
        super().__init__()
        self.guard = guard
        self.vault = vault
        self.private = False
        self.ids = itertools.count(1)
        self.commands = queue.SimpleQueue()
        self.fills = {}
        self.stopping = threading.Event()
        self.worker = threading.Thread(target=self.serve)
        self.proc = None
        self.running.add(self)
        QApplication.instance().aboutToQuit.connect(self.stop)
        self.worker.start()

    def stop(self):
        if not self.stopping.is_set():
            self.stopping.set()
            watchdog = threading.Timer(6, self.kill_if_stuck)
            watchdog.daemon = True
            watchdog.start()

    def kill_if_stuck(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def reply(self, message):
        if message == "root":
            return self.root
        if message == "start":
            return "vault" if self.vault else "desktop"
        if message == "private":
            self.private = True
            return "ready"
        if not self.private:
            return "deny"
        if message == "poll":
            if self.stopping.is_set():
                return "quit"
            try:
                item = self.commands.get_nowait()
                if isinstance(item, str):
                    return item
                deadline, command = self.fills.pop(item, (0, "idle"))
                return command if time.monotonic() < deadline else "idle"
            except queue.Empty:
                return "idle"
        if message.startswith("event "):
            _, number, payload = message.split(" ", 2)
            name, _, value = payload.partition(" ")
            if not self.stopping.is_set():
                self.event.emit(int(number), name, value)
            return "ok"
        if message.startswith("request "):
            _, kind, urls = message.split(" ", 2)
            source, target = urls.split("\n", 1)
            host = urlsplit(target).hostname
            typ = TYPES[int(kind)] if 0 <= int(kind) < len(TYPES) else "other"
            if host and not self.guard.rules.blocked(host, target, source, typ):
                return "allow"
            if host and not self.vault:
                self.guard.hit.emit(host)
        if message.startswith("style ") and not self.vault:
            selectors = self.guard.rules.selectors(message[6:])
            safe = json.dumps([s for s in selectors if not set("{}").intersection(s)])
            cleanup = EXT_CLEANUP if urlsplit(message[6:]).hostname == "ext.to" else ""
            return ("(()=>{const s=document.createElement('style');s.textContent=" +
                    safe + ".map(x=>x+'{display:none!important}').join('\\n');"
                    "document.documentElement.appendChild(s)})()" + cleanup)
        return "deny"

    def serve(self):
        try:
            with tempfile.TemporaryDirectory(prefix="FinchCEF-") as self.root:
                self.proc = p = subprocess.Popen(
                    [HOST], cwd=HOST.parent, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                with p:
                    try:
                        while size := p.stdout.read(4):
                            length, = struct.unpack("<I", size)
                            if length > 4194304:
                                break
                            msg = p.stdout.read(length).decode(errors="replace")
                            data = self.reply(msg).encode()
                            p.stdin.write(struct.pack("<I", len(data)) + data)
                            p.stdin.flush()
                    finally:
                        p.stdin.close()
                        try:
                            p.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            p.kill()
        except (OSError, ValueError, struct.error, RuntimeError):
            pass
        finally:
            if not self.stopping.is_set():
                self.failed.emit()
            self.stopped.emit()
            self.running.discard(self)


class Fullscreen:
    def __init__(self, view):
        self.view = view

    def toggleOn(self):
        return True

    def origin(self):
        return self.view.url()

    def accept(self):
        pass

    def reject(self):
        self.view.send("exit")


GOOGLE_SIGNIN = "https://accounts.google.com"


class CefView(QWidget):
    loadStarted = pyqtSignal()
    urlChanged = pyqtSignal(QUrl)
    titleChanged = pyqtSignal(str)
    loaded = pyqtSignal(int)
    dismissed = pyqtSignal()

    def __init__(self, browser, bridge):
        super().__init__()
        self.browser = browser
        self.bridge = bridge
        self.number = next(bridge.ids)
        self.retiring = False
        self.current = QUrl()
        self.opened = self.ready = False
        self.pending = None
        self.token = 0
        self.field_kind = "both"
        self.google_timer = QTimer(self, singleShot=True)
        self.google_timer.timeout.connect(self.check_google_step)
        self.google_deadline = 0
        self.google_candidate = None
        self.auto_token = None
        self.continuation = None
        self.expiry = QTimer(self, singleShot=True)
        self.expiry.timeout.connect(self.discard_login)
        browser.tabs.currentChanged.connect(self.discard_login)
        self.dismissed.connect(self.discard_login)
        self.urlChanged.connect(self.check_origin)
        self.ticket = None
        self.loadStarted.connect(self.cancel_fill)
        self.urlChanged.connect(self.cancel_fill)
        browser.tabs.currentChanged.connect(self.cancel_fill)
        self.callback = None
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(lambda: self.finish(False))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        bridge.event.connect(self.receive)
        bridge.failed.connect(self.dismissed)

    def stop_google_step(self):
        self.google_timer.stop()
        self.google_deadline = 0
        self.google_candidate = None

    def discard_login(self):
        self.stop_google_step()
        self.auto_token = None
        self.continuation = None
        self.expiry.stop()

    def check_origin(self, url):
        from vault_login import origin
        if self.continuation and origin(url) != self.continuation[0]:
            self.discard_login()

        if self.google_deadline and not self.google_route("challenge/pwd"):
            self.stop_google_step()

    def google_route(self, step):
        from vault_login import origin
        url = self.url()
        return origin(url) == GOOGLE_SIGNIN and url.path().removesuffix("/") in (
            "/signin/" + step, "/v2/signin/" + step, "/v3/signin/" + step)

    def may_follow_google(self):
        return (self.continuation and self.continuation[0] == GOOGLE_SIGNIN and
                self.expiry.isActive() and time.monotonic() < self.google_deadline and
                self.browser.isActiveWindow() and self.browser.tabs.currentWidget() is self and
                not self.browser.vault.session and not self.retiring)

    def check_google_step(self):
        if not self.may_follow_google():
            self.stop_google_step()
        elif self.google_route("identifier"):
            self.google_timer.start(150)
        elif self.google_route("challenge/pwd"):
            # Fresh isolated-world probe. No credentials go to the probe.
            self.probe(self.google_result)
        else:
            self.stop_google_step()

    def google_result(self, found):
        if not self.may_follow_google() or not self.google_route("challenge/pwd"):
            self.stop_google_step()
        elif self.google_password and self.google_candidate == self.url():
            site, (user, secret) = self.continuation
            self.discard_login()
            if user:
                self.fill(site, user, secret)
        else:
            # Require a second fresh probe at the same URL after the
            # transition. No secret is sent while waiting for the form.
            self.google_candidate = self.url() if self.google_password else None
            self.google_timer.start(750 if self.google_password else 250)

    def send(self, command):
        if self.opened:
            self.bridge.commands.put(f"{self.number} {command}")

    def url(self):
        return QUrl(self.current)

    def setUrl(self, url):
        if url.scheme() not in ("http", "https") or not url.host() or url.userInfo():
            self.urlChanged.emit(self.url())
            return
        target = bytes(url.toEncoded()).decode("ascii")
        self.loadStarted.emit()
        if not self.opened:
            self.opened = True
            self.send(f"open {int(self.winId())} {target}")
        elif self.ready:
            self.send("go " + target)
        else:
            self.pending = target

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "welcome"):
            self.welcome.setGeometry(self.rect())
        if self.ready:
            self.send("size")

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self.ready:
            self.send("focus")

    def back(self):
        self.send("back")

    def forward(self):
        self.send("forward")

    def reload(self):
        self.send("reload")

    def probe(self, callback):
        if callback != self.google_result:
            self.stop_google_step()
        self.google_password = False
        self.token += 1
        self.callback = callback
        self.timeout.start(5000)
        self.send(f"field {self.token}")

    def fill(self, site, user, password):
        # Never place field contents in a URL, JS source, log or clipboard.
        data = json.dumps([site, user, password], ensure_ascii=True, separators=(",", ":"))
        self.cancel_fill()
        self.ticket = object()
        self.bridge.fills[self.ticket] = (time.monotonic() + 2, f"{self.number} fill {self.token} {data}")
        self.bridge.commands.put(self.ticket)
        self.fill_timer = QTimer(self, singleShot=True)
        self.fill_timer.timeout.connect(self.fill_failed)
        self.fill_timer.start(5000)

    def cancel_fill(self):
        if self.ticket is not None:
            self.bridge.fills.pop(self.ticket, None)
            self.ticket = None
            self.fill_timer.stop()

    def fill_failed(self):
        self.cancel_fill()
        self.discard_login()
        if self.browser.tabs.currentWidget() is self:
            QMessageBox.information(self.browser, "Finch Vault",
                                    "The form changed or could not be filled safely. Try again.")

    def finish(self, found):
        self.timeout.stop()
        callback, self.callback = self.callback, None
        if callback:
            callback(found)

    def receive(self, number, name, value):
        if number != self.number or not self.opened:
            return
        if self.retiring:
            if name == "closed":
                self.deleteLater()
            return
        owner = self.browser
        if name == "ready":
            self.ready = True
            self.send("size")
            if self.pending:
                self.send("go " + self.pending)
                self.pending = None
        elif name in ("fieldblocked", "surfaceblocked", "overlayblocked", "linkblocked"):
            owner.record({"fieldblocked": "Text field", "surfaceblocked": "Page background",
                          "overlayblocked": "Invisible overlay", "linkblocked": "Unexpected external popup"}[name])
        elif name == "loading":
            self.auto_token = None
            if self.google_deadline:
                self.google_candidate = None
                self.google_timer.start(200)
            self.loadStarted.emit()
            self.callback = None
        elif name == "url":
            self.current = QUrl(value)
            self.urlChanged.emit(self.url())
        elif name == "title":
            self.titleChanged.emit(value)
        elif name == "loaded":
            self.loaded.emit(int(value))
        elif name == "filled":
            token, _, result = value.partition(" ")
            if token == str(self.token) and hasattr(self, "fill_timer"):
                if result == "google-next":
                    if self.continuation and self.continuation[0] == GOOGLE_SIGNIN:
                        self.auto_token = None
                        self.google_deadline = time.monotonic() + 10
                        self.google_timer.start(150)
                    return
                if result == "continue":
                    from vault_login import origin
                    if (self.auto_token == self.token and self.continuation and
                            self.expiry.isActive() and self.browser.isActiveWindow() and
                            self.browser.tabs.currentWidget() is self and
                            origin(self.url()) == self.continuation[0]):
                        site, (_, secret) = self.continuation
                        self.discard_login()
                        self.fill(site, "", secret)
                    return
                self.cancel_fill()
                if result != "yes":
                    self.fill_failed()
        elif name == "field":
            token, _, result = value.partition(" ")
            if token == str(self.token):
                self.google_password = result == "google-password"
                if self.google_password:
                    result = "password"
                self.field_kind = result
                self.finish(result in ("both", "username", "password"))
        elif name == "full":
            owner.fullscreen_request(self, Fullscreen(self))
        elif name == "normal":
            owner.restore_browser(self)
        elif name in ("dismiss", "closed", "crash"):
            self.loadStarted.emit()
            owner.restore_browser(self)
            self.dismissed.emit()
        elif name in ("newtab", "background") and not self.bridge.vault:
            owner.open_link(self, value, name == "background")
        elif name == "key" and owner.tabs.currentWidget() is self:
            actions = {"L": owner.focus_address, "T": owner.new_tab,
                       "D": owner.toggle_bookmark, "R": self.reload,
                       "W": lambda: owner.close_tab(owner.tabs.currentIndex())}
            if value in actions:
                actions[value]()


class CefVault(Vault):
    def unavailable(self):
        QMessageBox.information(self.browser, "Finch Vault",
            "Open a secure HTTPS page with a single visible login form. "
            "Embedded, ambiguous and cross-site forms are unsupported.")

    def open_session(self, view):
        from vault_login import Login
        self.session = Login(self.browser, view)
        self.session.finished.connect(self.ended)
        self.session.open()

    def check_field(self, view, callback):
        view.probe(callback)


class CefBrowser(Browser):
    vault_type = CefVault
    version_label = "CEF · development"

    def create_rules(self):
        return Rules(profile=self.data_dir, extra=SITE_FILTERS)

    def setup_engine(self):
        self.guard = Guard(self)
        self.bridge = Bridge(self.guard)
        self.bridge.failed.connect(self.failure)

    def failure(self):
        if self.vault.session:
            self.vault.session.reject()
        self.exit_fullscreen()
        QMessageBox.critical(self, "Finch CEF", "CEF stopped unexpectedly. Restart Finch CEF.")

    def create_view(self):
        view = CefView(self, self.bridge)
        view.loadStarted.connect(lambda: self.exit_fullscreen() if view is self.fullscreen_view else None)
        return view

    def open_link(self, source, value, background):
        if (source is not self.tabs.currentWidget() or self.vault.session
                or self.bridge.stopping.is_set()):
            return
        target = QUrl(value, QUrl.ParsingMode.StrictMode)
        if (not target.isValid() or target.scheme() not in ("http", "https")
                or not target.host() or target.userInfo()):
            return
        host = target.host(QUrl.ComponentFormattingOption.EncodeUnicode)
        if self.guard.rules.blocked(host, bytes(target.toEncoded()).decode("ascii"),
                                    bytes(source.url().toEncoded()).decode("ascii"), "popup"):
            self.record(host)
            return
        tab = self.new_tab()
        tab.setUrl(target)
        if background:
            self.tabs.setCurrentWidget(source)
            source.setFocus()

    def leave_video(self, view):
        view.send("exit")

    def dispose_view(self, view):
        if view.opened and self.bridge.worker.is_alive():
            view.retiring = True
            view.send("close")
        else:
            view.deleteLater()

    def closeEvent(self, event):
        if getattr(self, "closing", False):
            event.setAccepted(not Bridge.running)
            return
        super().closeEvent(event)
        if event.isAccepted():
            self.closing = True
            if self.vault.session:
                self.vault.session.reject()
            self.bridge.stop()
            event.ignore()
            self.setEnabled(False)
            self.finish_close()

    def finish_close(self):
        # Keep the Qt event loop pumping Win32 messages until native exit.
        if Bridge.running:
            QTimer.singleShot(25, self.finish_close)
        else:
            QTimer.singleShot(0, self.close)


def main():
    app = QApplication(sys.argv[:1])
    if not HOST.is_file():
        QMessageBox.critical(None, "Finch CEF", "Build the codec-enabled CEF host first.")
        return 1
    selection = deployment.choose() if CEF_BUNDLE else (DATA, False)
    if not selection:
        return 0
    data, portable = selection
    try:
        deployment.initialize(data)
        window = CefBrowser(data, portable)
    except (ValueError, OSError) as exc:
        QMessageBox.warning(None, "Finch data unavailable", str(exc))
        return 1
    window.show()
    if (data / "Startup.finch").is_file():
        QTimer.singleShot(0, lambda: window.identity.transfer(True, True))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
