from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from PyQt6.QtCore import QTimer
from finch import QApplication, Browser, destination
from rules import Rules, parse

rules = Rules(extra="""127.0.0.1##.ad-slot
||fixturevendor.test^$script,third-party
@@||fixturevendor.test/ok.js$script
||windowfixture.test^$popup
""")
for domain in ("news.example", "store.example", "video.example"):
    source = "https://" + domain + "/"
    assert rules.blocked("fixturevendor.test", "https://fixturevendor.test/x", source, "script")
    assert not rules.blocked("fixturevendor.test", "https://fixturevendor.test/x", source, "image")
    assert not rules.blocked("fixturevendor.test", "https://fixturevendor.test/ok.js", source, "script")
    assert rules.blocked("windowfixture.test", "https://windowfixture.test/", source, "popup")
    assert ".ad-slot" in rules.selectors(source)
assert not rules.blocked("fixturevendor.test", "https://fixturevendor.test/x", "https://fixturevendor.test/", "script")
assert rules.engine.check_network_urls("https://adnxs.com/a.js", source, "script").matched
assert rules.blocked("sub.DoubleClick.net.")
assert not rules.blocked("notdoubleclick.net")
rules.allow.add("sub.doubleclick.net")
assert not rules.blocked("a.sub.doubleclick.net")
assert set(parse(["0.0.0.0 ads.example # comment", "||example.org^"])) == {"ads.example"}
assert destination("test search").host() == "duckduckgo.com"
assert destination("example.org").scheme() == "https"

seen = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Windowed Windows builds have no stderr. Requests are recorded in seen.
        pass

    def do_GET(self):
        seen.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/":
            self.wfile.write(f'<img src="/ok"><script src="/ads.js"></script><div class="ad-slot">AD</div><img src="http://localhost:{self.server.server_port}/ad">'.encode())


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
Thread(target=server.serve_forever, daemon=True).start()
app = QApplication(["test"])
browser = Browser()
assert browser.profile.isOffTheRecord()
browser.guard.rules = rules
browser.guard.rules.block.add("localhost")
browser.show()
view = browser.tabs.currentWidget()
assert not browser.logo.pixmap(32, 32).isNull() and view.welcome.isVisible()
hidden = []
view.loadFinished.connect(lambda ok: view.page().runJavaScript("getComputedStyle(document.querySelector('.ad-slot')).display", lambda value: (hidden.append(value), QTimer.singleShot(200, app.quit))))
browser.address.setText(f"http://127.0.0.1:{server.server_port}/")
browser.navigate()
QTimer.singleShot(8000, app.quit)
app.exec()
server.shutdown()
assert view.welcome.isHidden()
assert "/ok" in seen and "/ad" not in seen and browser.count == 2 and "/ads.js" not in seen, (seen, browser.count)
assert hidden == ["none"], hidden
print("PASS")
