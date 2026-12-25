"""Run with the codec-enabled Windows host. --online uses no credentials."""
import ctypes
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from PyQt6.QtTest import QTest
from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication, QMessageBox

import deployment
from cef.check_sandbox import check, verify_host
from cef_desktop import Bridge, CefBrowser, EXT_CLEANUP
from identity import seal, unlock


def verify_renderers(*bridges):
    parents = ",".join(str(b.proc.pid) for b in bridges)
    query = """
        Get-CimInstance Win32_Process -Filter "Name='FinchCEF.exe'" |
          Where-Object { $_.ParentProcessId -in @(PARENTS) -and $_.CommandLine -match '--type=renderer' } |
          ForEach-Object {
            if ($_.CommandLine -match '--no-sandbox|--disable-sandbox') {exit 2}
            "$($_.ParentProcessId) $($_.ProcessId)"
          }
    """.replace("PARENTS", parents)
    output = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", query], text=True)
    seen = set()
    for line in output.splitlines():
        parent, pid = map(int, line.split())
        check(pid)
        seen.add(parent)
    assert seen == {b.proc.pid for b in bridges}


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if self.path in ("/field-popup", "/field-redirect", "/new-destination"):
            self.server.unwanted.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/countdown":
            script = EXT_CLEANUP.replace("location.hostname !== 'ext.to'", "location.hostname !== '127.0.0.1'")
            self.wfile.write(("""
                <button id="normal">Close</button><input id="searchbox">
                <a id="ordinary">Go to website</a>
                <div id="shell" style="position:fixed;inset:0"><button id="timer">3</button></div>
                <script>""" + script + """
                setTimeout(() => {
                  document.getElementById('timer').firstChild.data = 'Close Ad';
                  const layer = document.createElement('div');
                  layer.style.cssText = 'position:fixed;inset:0;background:#000c;z-index:9999';
                  layer.innerHTML = '<a>Go to website</a><button style="float:right"><span>3</span></button>';
                  document.body.appendChild(layer);
                  const search = document.getElementById('searchbox');
                  const rect = search.getBoundingClientRect();
                  const hit = () => document.elementFromPoint(rect.left+5,rect.top+5);
                  let covered = false;
                  setTimeout(() => {
                    covered = layer.contains(hit());
                    layer.querySelector('span').firstChild.data = 'Skip ad';
                  }, 30);
                  setTimeout(() => {
                    if (!document.getElementById('shell').offsetWidth &&
                         document.getElementById('normal').offsetWidth &&
                         document.getElementById('ordinary').offsetWidth &&
                         covered && !layer.offsetWidth && hit() === search)
                      document.title = 'Countdown cleared';
                  }, 100);
                },100);
                </script>""").encode())
            return
        if self.path == "/press":
            self.wfile.write(b"""
              <style>.hit {display:block;width:150px;height:130px}</style>
              <div class="hit" onclick="window.open('/field-popup');
                setTimeout(()=>location.assign('http://localhost:'+location.port+'/new-destination'),40)">Text</div>
              <a style="position:fixed;inset:0;opacity:0" href="/field-redirect"
                onclick="setTimeout(()=>this.remove(),150)"></a>
              <script>document.title='Overlay ready'</script>""")
            return
        if self.path == "/local-link":
            self.wfile.write(b"""<a href="/app" onclick="window.open('http://localhost:%d/new-destination')">
                <span style="display:block;width:150px;height:130px">Local</span></a>""" % self.server.server_port)
            return
        if self.path == "/card":
            self.wfile.write(b'<div style="height:150px" onclick="location.assign(\'/app\')">Card</div>')
            return
        if self.path == "/nested":
            self.wfile.write(b"""<button onclick="window.open('/app')">
                <span style="display:block;width:150px;height:130px">Open</span></button>""")
            return
        if self.path == "/cross":
            self.wfile.write(b"""<a href="http://localhost:%d/app" target="_blank">
                <span style="display:block;width:150px;height:130px">Open</span></a>""" % self.server.server_port)
            return
        if self.path == "/editor":
            self.wfile.write(b"""
              <textarea style="position:fixed;inset:0;width:100%%;height:100%%"
                onfocus="document.title='Editor focused'"
                onclick="window.open('http://localhost:%d/new-destination')"></textarea>
              """ % self.server.server_port)
            return
        if self.path == "/guard":
            self.wfile.write(b"""
              <input type="search" style="position:fixed;inset:0;width:100%;height:100%"
                     onfocus="document.title='Focused'">
              <a hidden href="/app" target="_blank">Continue</a>
              <script>
              window.addEventListener('pointerdown', e => {
                if (e.target.matches('input')) window.open('/field-popup');
              },true);
              document.querySelector('input').onclick = e => {
                setTimeout(()=>location.assign('/field-redirect'),50);
                setTimeout(()=>{
                  e.target.hidden=true;
                  const a=document.querySelector('a');
                  a.hidden=false;
                  a.style='display:block;height:140px';
                  document.title='Next link';
                },350);
              };
              </script>""")
            return
        if self.path == "/launcher":
            self.wfile.write(b'<iframe style="border:none" src="/tiles"></iframe>')
            return
        if self.path == "/tiles":
            self.wfile.write(b'<script>window.open("/automatic")</script>'
                             b'<a style="display:block;height:100px" target="_blank" href="/app">App</a>')
            return
        if self.path == "/app":
            self.wfile.write(b'<title>App</title><script>document.title=window.opener?"Unsafe":"Isolated"</script>')
            return
        self.wfile.write(b'<title>Finch test</title><input type=password>'
                         b'<img src="http://blocked.invalid/image">')


def wait(label, condition, seconds=18):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(label)
        QTest.qWait(30)
    print("PASS", label, flush=True)


def click_tile(view):
    # Send mouse input only to the test view's embedded child window.
    user = ctypes.WinDLL("user32")
    user.ChildWindowFromPointEx.argtypes = [wintypes.HWND, wintypes.POINT, wintypes.UINT]
    user.ChildWindowFromPointEx.restype = wintypes.HWND
    hwnd = int(view.winId())
    point = wintypes.POINT(40, 40)
    child = user.ChildWindowFromPointEx(hwnd, point, 7)
    assert child and child != hwnd
    for _ in range(6):
        name = ctypes.create_unicode_buffer(128)
        user.GetClassNameW(wintypes.HWND(child), name, 128)
        if name.value.startswith("Chrome_WidgetWin"):
            break
        inner = user.ChildWindowFromPointEx(child, point, 7)
        if not inner or inner == child:
            break
        child = inner
    for msg, flags in [(0x200, 0), (0x201, 1), (0x202, 0)]:
        assert user.PostMessageW(wintypes.HWND(child), msg, flags, 40 | (40 << 16))


def exercise(window, url):
    view = window.tabs.currentWidget()
    events = []
    view.loaded.connect(events.append)
    policy = window.guard.rules
    for host in ("record.betonlineaffiliates.ag", "record.revenuenetwork.com", "new.example"):
        assert policy.blocked(host, "https://" + host + "/", "https://ext.to/", "popup")
    assert policy.blocked("iqnhfudzyligc.site", "https://iqnhfudzyligc.site/", "https://ext.to/", "xmlhttprequest")
    for host in ("qulvebgvteimi.site", "bqjngtezslave.space", "ledqodgbcnrvc.site"):
        target = "https://" + host + "/abc"
        for kind in ("xmlhttprequest", "script", "subdocument", "popup"):
            assert policy.blocked(host, target, "https://example.org/", kind), (host, kind)
        assert not policy.blocked(host, target, target, "xmlhttprequest")
    fresh = "abcdefghijklm.site"
    assert policy.blocked(fresh, "https://" + fresh + "/123", "https://ext.to/", "xmlhttprequest")
    assert not policy.blocked(fresh, "https://" + fresh + "/123", "https://example.org/", "xmlhttprequest")
    for host in ("record.betonlineaffiliates.ag", "record.revenuenetwork.com"):
        assert policy.blocked(host, "https://" + host + "/", "https://example.org/", "popup")
    assert not policy.blocked(fresh, "https://" + fresh + "/icon.png", "https://ext.to/", "image")
    assert not policy.blocked("challenges.cloudflare.com", "https://challenges.cloudflare.com/",
                              "https://ext.to/", "xmlhttprequest")
    assert not policy.blocked("ext.to", "https://ext.to/search/", "https://ext.to/", "xmlhttprequest")
    assert not policy.blocked("ext.to", "https://ext.to/search/", "https://ext.to/", "popup")
    assert not policy.blocked("drive.google.com", "https://drive.google.com/", "https://www.google.com/", "popup")
    window.guard.rules.block.add("blocked.invalid")
    assert window.bridge.reply("request 4 https://example.org/\nhttps://blocked.invalid/a") == "deny"
    window.address.setText(url + "?private=yes#secret")
    window.navigate()
    wait("private CEF page", lambda: window.bridge.private and 200 in events)
    wait("title and blocking", lambda: window.count and window.tabs.tabText(0) == "Finch test")
    if getattr(sys, "frozen", False):
        from cef_desktop import HOST
        verify_host(window.bridge.proc.pid, HOST)
    assert window.bridge.reply("request 4 https://example.org/\nhttps://filtered.invalid/a") == "deny"
    assert window.bridge.reply("request 4 https://example.org/\nhttps://example.org/a") == "allow"
    window.toggle_bookmark()
    data = window.identity.snapshot()
    assert data["bookmarks"] == [url] and not data["tabs"]
    encrypted = seal(data, "testing only 123456")
    window.toggle_bookmark()
    window.identity.apply(unlock(encrypted, "testing only 123456"))
    assert window.identity.bookmarks == [url]
    window.list_bookmarks()
    closed = set()
    window.bridge.event.connect(lambda i, name, _: closed.add(i) if name == "closed" else None)
    for _ in range(10):
        window.saved_menu.actions()[1].trigger()
        tab = window.tabs.currentWidget()
        number = tab.number
        wait("Feather bookmark in new tab", lambda: tab.url() == QUrl(url))
        window.close_tab(1)
        wait("only child closed", lambda: number in closed)
        assert window.isVisible() and not window.bridge.stopping.is_set()
        assert window.tabs.currentWidget() is view
    with patch.object(window.vault, "unavailable") as denied:
        window.vault.request()
        denied.assert_called_once()
    print("PASS HTTP vault refusal", flush=True)
    events.clear()
    assert EXT_CLEANUP in window.bridge.reply("style https://ext.to/")
    assert EXT_CLEANUP not in window.bridge.reply("style https://www.google.com/")
    view.setUrl(QUrl(url + "countdown"))
    wait("ad countdown hidden, normal controls intact", lambda: window.tabs.tabText(0) == "Countdown cleared", 5)
    events.clear()
    denied_events = []
    window.bridge.event.connect(lambda i, n, v: denied_events.append(i) if n == "fieldblocked" else None)
    view.setUrl(QUrl(url + "guard"))
    wait("field fixture", lambda: 200 in events)
    QTest.qWait(250)
    click_tile(view)
    wait("popup and same-tab field redirect blocked", lambda: len(denied_events) >= 2, 3)
    assert window.tabs.count() == 1 and view.url() == QUrl(url + "guard")
    wait("field fixture switched to real link", lambda: window.tabs.tabText(0) == "Next link", 3)
    QTest.qWait(80)
    click_tile(view)
    wait("immediate genuine link still works", lambda: window.tabs.tabText(1) == "Isolated", 3)
    window.close_tab(1)
    events.clear()
    view.setUrl(QUrl(url + "editor"))
    wait("editor ready", lambda: 200 in events)
    QTest.qWait(250)
    denied_events.clear()
    click_tile(view)
    wait("different host blocked and editor focused", lambda: denied_events and
         window.tabs.tabText(0) == "Editor focused", 3)
    assert window.tabs.count() == 1
    events.clear()
    view.setUrl(QUrl(url + "launcher"))
    wait("launcher loaded", lambda: 200 in events)
    QTest.qWait(400)
    assert window.tabs.count() == 1
    window.open_link(view, "https://blocked.invalid/", False)
    window.open_link(view, "javascript:alert(1)", False)
    assert window.tabs.count() == 1
    click_tile(view)
    wait("iframe tile opens isolated tab", lambda: window.tabs.tabText(1) == "Isolated", 5)
    assert window.tabs.count() == 2 and window.tabs.currentWidget().url() == QUrl(url + "app")
    window.close_tab(1)
    blocked = []
    window.bridge.event.connect(lambda i, n, v: blocked.append(n) if n.endswith("blocked") else None)
    def load_fixture(path):
        events.clear()
        view.setUrl(QUrl(url + path))
        wait(path + " ready", lambda: 200 in events)
        QTest.qWait(250)

    load_fixture("press")
    click_tile(view)
    wait("invisible full-page anchor blocked", lambda: "overlayblocked" in blocked, 3)
    QTest.qWait(250)
    click_tile(view)
    wait("plain content popup and cross-origin redirect blocked",
         lambda: blocked.count("surfaceblocked") >= 2, 3)
    assert view.url() == QUrl(url + "press") and window.tabs.count() == 1
    for fixture in ("nested", "cross"):
        load_fixture(fixture)
        click_tile(view)
        wait(fixture + " genuine control opens", lambda: window.tabs.tabText(1) == "Isolated", 4)
        window.close_tab(1)
    load_fixture("local-link")
    click_tile(view)
    wait("local link works without external popup", lambda: "linkblocked" in blocked and
         window.tabs.tabText(0) == "Isolated" and window.tabs.count() == 1, 4)
    load_fixture("card")
    click_tile(view)
    wait("same-origin script card", lambda: window.tabs.tabText(0) == "Isolated", 4)
    if "--online" in sys.argv:
        events.clear()
        view.setUrl(QUrl("https://the-internet.herokuapp.com/login"))
        wait("HTTPS login fixture", lambda: 200 in events, 35)
        QTest.qWait(750)
        window.vault.request()
        wait("isolated password presence test", lambda: window.vault.session)
        session = window.vault.session
        other = session.bridge
        statuses = []
        session.web.loaded.connect(statuses.append)
        wait("vault page", lambda: 200 in statuses, 35)
        assert other.private and other.root != window.bridge.root
        assert other.proc.pid != window.bridge.proc.pid
        verify_renderers(window.bridge, other)
        QApplication.clipboard().dataChanged.emit()
        wait("clipboard signal closes vault", lambda: not window.vault.session)
        wait("vault cleanup", lambda: not other.worker.is_alive())
        assert not Path(other.root).exists() and other.proc.returncode == 0
        for reason in ("timeout", "switch", "navigation"):
            window.vault.request()
            wait("reopen for " + reason, lambda: window.vault.session)
            session = window.vault.session
            other = session.bridge
            wait("private vault host", lambda: session.web.ready)
            if reason == "timeout":
                session.timer.start(10)
            elif reason == "switch":
                window.new_tab()
                window.close_tab(1)
            else:
                view.setUrl(QUrl(url))
            wait(reason + " ends session", lambda: not window.vault.session)
            wait("process exit", lambda: not other.worker.is_alive())
            assert not Path(other.root).exists() and other.proc.returncode == 0


def main():
    app = QApplication([])
    with tempfile.TemporaryDirectory() as profile, ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        server.unwanted = []
        threading.Thread(target=server.serve_forever, daemon=True).start()
        deployment.initialize(Path(profile))
        with (Path(profile) / "filters.txt").open("a", encoding="utf-8") as f:
            f.write("\n||filtered.invalid^$image\n")
        window = CefBrowser(Path(profile))
        window.show()
        with patch.object(QMessageBox, "critical", side_effect=lambda *a: print("Host failed", flush=True)), \
             patch.object(QMessageBox, "information", return_value=None):
            try:
                exercise(window, f"http://127.0.0.1:{server.server_port}/")
            finally:
                window.identity.checkpoint()
                with patch.object(window.identity, "confirm_exit", return_value=True):
                    window.close()
                wait("host shutdown", lambda: not Bridge.running and not window.isVisible())
                server.shutdown()
                print("exit", window.bridge.proc.returncode, flush=True)
        assert not server.unwanted, server.unwanted
        assert window.bridge.proc.returncode == 0 and not Path(window.bridge.root).exists()


if __name__ == "__main__":
    main()
