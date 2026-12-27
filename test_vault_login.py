"""Exercise the picker using only synthetic records and a disposable profile."""
from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QUrl
import cef_desktop as desktop
import deployment
import vault_login as login
from test_cef_desktop import wait, click_tile

SITE = "https://login.finch.invalid"


def test_picker(browser, root):
    if not login.CEF_BUNDLE:
        sys.path.insert(0, str(login.SOURCE))
    from storage import Store
    path = root / "FinchVault/vault.fv"
    password = "test-only phrase"
    Store(path, password, True).save([
        [SITE + "/path?tag=private", "dummy-one", "dummy1"],
        ["login.finch.invalid", "dummy-two@example.invalid", 'p@ss"word test'],
        [SITE + ".other.invalid", "suffix", "dummy"],
        [SITE + ":444", "port", "dummy"],
        ["http://login.finch.invalid", "plaintext", "dummy"],
        ["https://login.finch.invalid@other.invalid", "userinfo", "dummy"],
        ["https://finch.invalid", "parent", "dummy"]])
    view = browser.tabs.currentWidget()
    with patch.object(view, "send") as send:
        view.current = QUrl(SITE + "/login?private=yes#test")
        browser.vault.open_session(view)
        dialog = browser.vault.session
        dialog.master.setText("wrong")
        dialog.action.click()
        assert not dialog.matches and not dialog.master.text()
        dialog.master.setText(password)
        dialog.action.click()
        assert len(dialog.matches) == 2 and dialog.action.text() == "Login"
        assert not dialog.master.text() and not send.called
        dialog.accounts.setCurrentIndex(1)
        with patch.object(view.bridge, "commands"):
            dialog.action.click()
        assert not dialog.matches and not browser.vault.session
        payload = view.bridge.fills[view.ticket][1]
        assert 'dummy-two@example.invalid' in payload and 'private' not in payload and password not in payload
        view.cancel_fill()
        assert not view.bridge.fills
        for reason in ("expiry", "origin", "switch"):
            view.continuation = (SITE, ("example", "dummy"))
            view.expiry.start(60000)
            if reason == "expiry":
                view.expiry.timeout.emit()
            elif reason == "origin":
                view.check_origin(QUrl(SITE + ":444"))
            else:
                browser.new_tab()
                browser.close_tab(1)
            assert view.continuation is None
        for reason in ("timeout", "switch", "navigation"):
            browser.vault.open_session(view)
            dlg = browser.vault.session
            dlg.master.setText(password)
            dlg.action.click()
            assert dlg.matches
            if reason == "timeout":
                dlg.timer.timeout.emit()
            elif reason == "switch":
                browser.new_tab()
                browser.close_tab(1)
            else:
                view.loadStarted.emit()
            assert not dlg.matches and not browser.vault.session
    view.current = QUrl()
    print("PASS unlock, exact origins, explicit selection and cancellation", flush=True)


def test_host(browser):
    view = browser.tabs.currentWidget()
    titles, results, loads = [], [], []
    view.loaded.connect(loads.append)
    view.titleChanged.connect(titles.append)
    browser.bridge.event.connect(lambda i,n,v: results.append(v) if n == "filled" else None)
    steps = tuple("/v3/signin/identifier?" + mode for mode in
                  ("script", "otp", "other", "spa", "reload", "switcher", "ambiguous", "mismatch", "hidden"))
    for path in ("/bad", "/more", "/named", "/override", "/changed", "/ok", "/first", "/second", "/amazon", "/script", "/auto", *steps):
        titles.clear()
        loads.clear()
        view.setUrl(QUrl(SITE + path))
        wait("loaded " + path, lambda: 200 in loads and "ready" in titles)
        QTest.qWait(200)
        with patch.object(browser.vault, "unavailable") as denied:
            browser.vault.request()
            wait("field response", lambda: denied.called or browser.vault.session)
            if path in ("/bad", "/more", "/named", "/override"):
                assert denied.called and not browser.vault.session
                continue
        dlg = browser.vault.session
        if path == "/second":
            assert dlg.master.isHidden() and dlg.matches == [("dummy-two@example.invalid", 'p@ss"word test')]
            assert view.continuation is None
        else:
            dlg.master.setText("test-only phrase")
            dlg.action.click()
            assert len(dlg.matches) == 2
            dlg.accounts.setCurrentIndex(1)
        if path == "/changed":
            wait("field replaced", lambda: "swapped" in titles)
        results.clear()
        with patch.object(QMessageBox, "information"):
            dlg.action.click()
            wait("fill outcome", lambda: results, 7)
        if path == "/first":
            assert view.continuation and view.expiry.isActive()
        if path == "/changed":
            assert results[-1].endswith(" no") and "filled" not in titles
        else:
            wait("selected login filled", lambda: "filled" in titles)
            assert results[-1].endswith(" yes") and "unsafe" not in titles
            if path in steps:
                mode = path.split("?")[-1]
                with patch.object(QMessageBox, "information"):
                    if mode != "script":
                        browser.activateWindow()
                        view.setFocus()
                        QTest.qWait(250)
                        click_tile(view)
                    wait("password page " + mode, lambda: "next" in titles)
                    if mode in ("spa", "reload", "switcher"):
                        wait("verified account filled " + mode, lambda: "automatic" in titles, 6)
                        assert not view.continuation and titles.count("automatic") == 1
                    else:
                        QTest.qWait(1000)
                        assert "automatic" not in titles and "wrong" not in titles
                        if mode not in ("ambiguous", "hidden", "mismatch"):
                            assert not view.google_deadline
                    assert "unsafe" not in titles
                    if mode == "hidden":
                        # When the account cannot be verified, only an explicit
                        # manual Login may fill the password.
                        browser.vault.request()
                        wait("manual Google picker", lambda: browser.vault.session)
                        manual = browser.vault.session
                        assert manual.master.isHidden() and view.field_kind == "password"
                        manual.action.click()
                        wait("manual Google password", lambda: "automatic" in titles)
                        assert titles.count("automatic") == 1
                view.discard_login()
            if path == "/script":
                wait("script transition", lambda: "next" in titles)
                QTest.qWait(800)
                assert "automatic" not in titles and len(results) == 1
            if path == "/auto":
                QTest.qWait(300)
                browser.activateWindow()
                view.setFocus()
                QTest.qWait(250)
                click_tile(view)
                wait("trusted Continue", lambda: "next" in titles)
                wait("one password fill", lambda: "automatic" in titles, 5)
                assert view.continuation is None and "unsafe" not in titles
    print("PASS cross-origin and multiple-password refusal, DOM replacement, explicit fill", flush=True)


if __name__ == "__main__":
    app = QApplication([])
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
        root = Path(folder)
        deployment.initialize(root)
        if "--fixture" in sys.argv:
            desktop.HOST = desktop.ROOT / "build/vault-native/Release/FinchCEF.exe"
            assert desktop.HOST.is_file()
        w = desktop.CefBrowser(root)
        w.show()
        try:
            test_picker(w, root)
            if "--fixture" in sys.argv:
                with patch.object(desktop, "GOOGLE_SIGNIN", SITE):
                    test_host(w)
        finally:
            w.close()
            wait("clean shutdown", lambda: not desktop.Bridge.running)
