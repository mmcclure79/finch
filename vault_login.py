"""Native, one-use Finch Vault picker for the CEF shell. No clipboard or network."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

from cryptography.exceptions import InvalidTag
from PyQt6.QtCore import QLockFile, QTimer, QUrl, Qt
from PyQt6.QtWidgets import (QComboBox, QDialog, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QVBoxLayout, QHBoxLayout)
from rules import ROOT, CEF_BUNDLE
from vault import eligible

SOURCE = ROOT.parents[2] / "Vault/Source" if not CEF_BUNDLE else None


def origin(url):
    if not url.isValid() or not eligible(url) or url.port(443) == 0:
        return ""
    host = url.host(QUrl.ComponentFormattingOption.EncodeUnicode)
    if ":" in host:
        host = "[" + host + "]"
    return "https://" + host + ("" if url.port(443) == 443 else ":" + str(url.port()))


def saved_origin(site):
    if not isinstance(site, str) or not site or "\\" in site or any(c.isspace() for c in site):
        return ""
    # Manually entered hostnames represent HTTPS on its default port.
    if "://" not in site:
        if "." not in site or any(c in site for c in "/:@?#"):
            return ""
        site = "https://" + site
    return origin(QUrl(site, QUrl.ParsingMode.StrictMode))


def read_matches(path, master, site):
    if CEF_BUNDLE:
        from storage import Store
    else:
        spec = importlib.util.spec_from_file_location("finch_store", SOURCE / "storage.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        Store = module.Store
    return [(user, password) for address, user, password in Store(path, master).items
            if saved_origin(address) == site and isinstance(user, str) and isinstance(password, str)
            and password and not any(c in user + password for c in "\r\n\0")
            and len(user) <= 32767 and len(password) <= 32767]


def manage(parent):
    cmd = [ROOT / "Finch Vault.exe"] if CEF_BUNDLE else [sys.executable, SOURCE / "main.py"]
    try:
        subprocess.Popen(cmd, cwd=ROOT if CEF_BUNDLE else SOURCE,
                         env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
    except OSError:
        QMessageBox.warning(parent, "Finch Vault", "Could not start the local vault.")


class Login(QDialog):
    def __init__(self, browser, owner):
        super().__init__(browser)
        self.setWindowTitle("Finch Vault")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(365)
        self.owner = owner
        self.browser = browser
        self.address = owner.url()
        self.site = origin(self.address)
        self.token = owner.token
        self.matches = []
        self.approved = False
        self.path = Path(os.environ["LOCALAPPDATA"]) / "FinchVault/vault.fv"
        self.guard = QLockFile(str(self.path.with_name("vault.lock")))
        self.guard.setStaleLockTime(0)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Finch Vault")
        heading.setStyleSheet("font-size:20px;font-weight:bold")
        layout.addWidget(heading)
        self.status = QLabel()
        for label in (QLabel(self.site), self.status):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        self.master = QLineEdit(placeholderText="Vault password", echoMode=QLineEdit.EchoMode.Password)
        self.accounts = QComboBox()
        self.accounts.hide()
        layout.addWidget(self.master)
        layout.addWidget(self.accounts)
        self.action = QPushButton("Unlock")
        self.action.setDefault(True)
        self.action.clicked.connect(self.proceed)
        layout.addWidget(self.action)
        row = QHBoxLayout()
        for label, slot in (("Manage logins", self.manage), ("Cancel", self.reject)):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(slot)
            row.addWidget(button)
        layout.addLayout(row)
        self.setStyleSheet("""
            QDialog {background:#f2f7f6} QLabel {color:#113638}
            QLineEdit,QComboBox {background:white;color:#113638;padding:9px;border:1px solid #acc6c0}
            QPushButton {padding:9px;border-radius:7px;background:#143b39;color:white}
            QPushButton:disabled {background:#627d78}
        """)
        if not self.path.is_file():
            self.master.hide()
            self.action.hide()
            self.status.setText("Choose Manage logins to create your local vault.")
        else:
            self.status.hide()
            self.master.setFocus()
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.reject)
        self.timer.start(180000)
        owner.loadStarted.connect(self.reject)
        owner.urlChanged.connect(self.reject)
        browser.tabs.currentChanged.connect(self.reject)
        self.finished.connect(self.clear)
        pending = owner.continuation
        owner.discard_login()
        if pending and pending[0] == self.site and owner.field_kind == "password":
            self.matches = [pending[1]]
            self.master.hide()
            self.status.show()
            self.show_accounts()

    def manage(self):
        self.reject()
        manage(self.browser)

    def clear(self):
        self.timer.stop()
        self.master.clear()
        self.matches.clear()
        self.accounts.clear()
        self.guard.unlock()
        if not self.approved:
            self.owner.send("forget")

    def proceed(self):
        if (not self.site or self.owner is not self.browser.tabs.currentWidget() or
                self.owner.url() != self.address or self.token != self.owner.token):
            self.reject()
            return
        if self.matches:
            index = self.accounts.currentIndex()
            if index < 0:
                return
            user, password = self.matches[index]
            self.approved = True
            if self.owner.field_kind == "username":
                self.owner.continuation = (self.site, (user, password))
                self.owner.auto_token = self.token
                self.owner.expiry.start(60000)
                password = ""
            elif self.owner.field_kind == "password":
                user = ""
            self.owner.fill(self.site, user, password)
            self.accept()
            return
        self.status.show()
        if not self.guard.tryLock():
            self.status.setText("Close any open Finch Vault window and try again.")
            return
        try:
            self.matches = read_matches(self.path, self.master.text(), self.site)
        except (InvalidTag, ValueError, TypeError, OSError, ImportError):
            self.guard.unlock()
            self.status.setText("Could not unlock Finch Vault. Check your password and vault file.")
            return
        finally:
            self.master.clear()
        self.master.hide()
        if not self.matches:
            self.guard.unlock()
            self.status.setText("No saved login for this site.")
            self.action.hide()
            return
        self.show_accounts()

    def show_accounts(self):
        for i, (user, _) in enumerate(self.matches, 1):
            self.accounts.addItem(f"{i}. {user}" if user else f"Account {i}")
        self.accounts.show()
        self.status.setText({
            "username": "Fill username now and password after Continue on this page. Submit yourself.",
            "password": "Fill password only. Check the account before continuing.",
            "both": "Fill this page without submitting."
        }[self.owner.field_kind])
        self.action.setText("Login")
        self.action.setAutoDefault(False)
        self.action.setDefault(False)
        self.accounts.setFocus()
        self.timer.start(30000)
        self.adjustSize()
