"""Finch Feather v1. Only explicitly selected data crosses the profile boundary."""
import json
import hashlib
from datetime import datetime
from PyQt6.QtCore import QSettings
import os
import unicodedata
from pathlib import Path
from PyQt6.QtCore import QUrl, QSaveFile, QIODevice, Qt
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QInputDialog,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QVBoxLayout)
from rules import parse

HEADER = b"FINCH-ID\x01"
LIMIT = 4 * 1024 * 1024
CAPS = {"bookmarks": 1000, "tabs": 60, "block": 10000, "allow": 1000}


def clean(url):
    u = QUrl(url)
    if (not u.isValid() or u.scheme() not in ("https", "http") or
            not u.host() or u.userInfo() or u.host() == "vault.bitwarden.com"):
        return ""
    u.setQuery(None)
    u.setFragment(None)
    result = bytes(u.toEncoded()).decode("ascii")
    return result if len(result) <= 4096 else ""


def validate(data):
    if type(data) is not dict or data.keys() != CAPS.keys():
        raise ValueError("Unknown Feather format.")
    for key, entries in data.items():
        if type(entries) is not list or len(entries) > CAPS[key]:
            raise ValueError(f"Limit exceeded for {key} ({CAPS[key]} maximum).")
        for value in entries:
            if type(value) is not str or not value or len(value) > 4096:
                raise ValueError("Invalid Feather entry.")
            if key in ("bookmarks", "tabs"):
                if clean(value) != value:
                    raise ValueError("Unsupported web address.")
            elif len(value) > 253 or list(parse([value])) != [value]:
                raise ValueError("Invalid domain.")
    return data


def cipher(password, salt):
    from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    kdf = Argon2id(salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536)
    return AESGCM(kdf.derive(unicodedata.normalize("NFC", password).encode()))


def seal(data, password):
    if len(password.strip()) < 12:
        raise ValueError("Use a passphrase of at least 12 characters.")
    salt = os.urandom(16)
    return encrypt_snapshot(data, salt, cipher(password, salt))


def encrypt_snapshot(data, salt, key):
    raw = json.dumps(validate(dict(data, tabs=[]))).encode()
    if len(raw) > LIMIT - 64:
        raise ValueError("Choose fewer items for this Feather.")
    nonce = os.urandom(12)
    return HEADER + salt + nonce + key.encrypt(nonce, raw, HEADER)


class Recovery:
    def __init__(self, folder, password):
        name = datetime.now().strftime("Finch Recovery %Y-%m-%d %H%M%S ")
        self.path = folder / (name + os.urandom(6).hex() + ".finch")
        self.salt = os.urandom(16)
        self.key = cipher(password, self.salt)
        self.digest = None
        self.previous = None

    def update(self, data, state):
        if self.previous == state:
            return
        if self.digest is not None:
            with self.path.open("rb") as f:
                if hashlib.sha256(f.read(LIMIT + 1)).digest() != self.digest:
                    raise ValueError("The recovery copy was changed outside Finch.")
        elif self.path.exists():
            raise ValueError("Choose a new recovery file.")
        blob = encrypt_snapshot(data, self.salt, self.key)
        save(self.path, blob)
        self.digest = hashlib.sha256(blob).digest()
        self.previous = state


def unlock(blob, password):
    from cryptography.exceptions import InvalidTag
    if not blob.startswith(HEADER) or not len(HEADER)+44 <= len(blob) <= LIMIT:
        raise ValueError("Unsupported, oversized or incomplete Finch Feather.")
    body = blob[len(HEADER):]
    try:
        raw = cipher(password, body[:16]).decrypt(body[16:28], body[28:], HEADER)
        data = validate(json.loads(raw))
        data["tabs"] = []  # Ignore legacy tab URLs. Retain the empty v1 compatibility field.
        return data
    except (InvalidTag, RecursionError, ValueError) as exc:
        raise ValueError("Incorrect passphrase or damaged Feather.") from exc


def save(path, blob):
    output = QSaveFile(str(path))
    if (not output.open(QIODevice.OpenModeFlag.WriteOnly) or
            output.write(blob) != len(blob) or not output.commit()):
        raise OSError(output.errorString())


class Identity:
    def __init__(self, browser, button):
        self.browser = browser
        self.bookmarks = []
        self.extra = {"allow": set(), "block": set()}
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                  "FinchBrowser", "Preferences")
        if browser.data_dir:
            self.settings = QSettings(str(browser.data_dir / "Preferences.ini"), QSettings.Format.IniFormat)
        self.settings.setFallbacksEnabled(False)
        self.reminders = self.settings.value("multiComputerReminders", False, type=bool)
        self.recovery = None
        self.baseline = None
        self.dismissed = False
        self.due = False
        self.button = button
        self.menu = QMenu(button)
        button.setMenu(self.menu)
        self.menu.aboutToShow.connect(self.refresh)

    def set_reminders(self, enabled):
        self.reminders = enabled
        self.settings.setValue("multiComputerReminders", enabled)
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            QMessageBox.warning(self.browser, "Preference unavailable",
                                "This change applies only until Finch closes.")
        if enabled:
            self.checkpoint()
        else:
            self.baseline = None
            self.changed()

    def recovery_option(self):
        if self.recovery:
            self.recovery = None
            return
        consent = QMessageBox.question(self.browser, "Session crash recovery",
            "Create a new encrypted Feather and update it after each change to bookmarks, "
            "blocked domains and allowed domains? All three are included. "
            "Finch keeps the encryption key in memory until you stop or quit. "
            "Choose a separate drive to protect against disk failure.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if consent != QMessageBox.StandardButton.Yes:
            return
        folder = QFileDialog.getExistingDirectory(self.browser, "Choose a recovery folder")
        if not folder:
            return
        password, ok = QInputDialog.getText(self.browser, "Crash recovery",
            "New recovery passphrase (12+ characters)", QLineEdit.EchoMode.Password)
        if not ok:
            return
        repeat, ok = QInputDialog.getText(self.browser, "Crash recovery",
            "Confirm passphrase", QLineEdit.EchoMode.Password)
        if not ok:
            return
        if password != repeat or len(password.strip()) < 12:
            QMessageBox.warning(self.browser, "Recovery off", "Use matching passphrases of at least 12 characters.")
            return
        try:
            self.recovery = Recovery(Path(folder), password)
        except (ImportError, OSError, ValueError) as error:
            QMessageBox.warning(self.browser, "Recovery off", str(error))
            return
        self.changed()
        if self.recovery:
            QMessageBox.information(self.browser, "Recovery on for this session",
                f"Saved {self.recovery.path.name}. Restore it with Import Finch Feather. "
                "Keep the passphrase separately. Stopping leaves the file in place.")

    def state(self):
        rules = self.browser.guard.rules
        return (frozenset(self.bookmarks), frozenset(rules.block), frozenset(rules.allow))

    def checkpoint(self):
        # Compare the selection screen's starting state, so deliberately
        # omitted entries do not immediately trigger another reminder.
        self.baseline = self.state() if self.reminders else None
        self.dismissed = False
        self.changed()

    def changed(self):
        self.browser.update_star()
        if self.recovery:
            try:
                self.recovery.update(self.snapshot(), self.state())
            except (OSError, ValueError) as error:
                self.recovery = None
                QMessageBox.warning(self.browser, "Crash recovery stopped",
                                    f"Could not update the Feather. {error} Start recovery again or export manually.")
        if not self.reminders or self.baseline is None:
            self.due = False
            self.button.setText("Identity")
            self.button.setToolTip("")
            self.browser.statusBar().hide()
            return
        marks, blocks, allowed = [len(old ^ new) for old, new in zip(self.baseline, self.state())]
        self.summary = f"{marks} bookmarks · {blocks} blocked domains · {allowed} allowed domains"
        self.due = not self.dismissed and (marks + blocks >= 5 or allowed > 0)
        self.button.setText("Identity •" if self.due else "Identity")
        self.button.setToolTip(self.summary)
        self.browser.feather_note.setText("Time for a new Feather?   " + self.summary)
        self.browser.statusBar().setVisible(self.due)

    def dismiss(self):
        self.dismissed = True
        self.changed()

    def confirm_exit(self):
        if not self.due:
            return True
        box = QMessageBox(self.browser)
        box.setWindowTitle("Save a new Finch Feather?")
        box.setText("Your Feather data has changed. Session bookmarks disappear on exit.")
        box.setInformativeText(self.summary + "\nReview allowed domains separately when exporting.")
        export = box.addButton("Export Feather…", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Exit without exporting", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        if box.clickedButton() == export:
            return bool(self.transfer(False))
        return box.clickedButton() == discard

    def refresh(self):
        m = self.menu
        m.clear()
        url = clean(self.browser.tabs.currentWidget().url())
        title = "Remove bookmark" if url in self.bookmarks else "Bookmark this page"
        m.addAction(title, lambda: self.toggle(url)).setEnabled(bool(url))
        m.addAction("Export Finch Feather…", lambda: self.transfer(False))
        m.addAction("Import Finch Feather…", lambda: self.transfer(True))
        m.addSeparator()
        if self.browser.data_dir:
            m.addAction("Save startup Feather…", lambda: self.transfer(False, True))
            from PyQt6.QtGui import QDesktopServices
            m.addAction("Open Finch Data folder", lambda: QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(self.browser.data_dir))))
            if self.browser.portable:
                m.addAction("Install Finch locally…", self.install_local)
            m.addSeparator()
        option = m.addAction("Multi-computer Feather reminders")
        option.setCheckable(True)
        option.setChecked(self.reminders)
        option.triggered.connect(self.set_reminders)
        m.addAction("Stop crash recovery" if self.recovery else "Start crash recovery…", self.recovery_option)
        if self.recovery:
            m.addAction(self.recovery.path.name).setEnabled(False)
        m.addSeparator()
        m.addAction("Session bookmarks · Export to keep").setEnabled(False)
        for item in self.bookmarks:
            m.addAction(item[:90].replace("&", "&&"),
                        lambda checked=False, link=item: self.browser.new_tab().setUrl(QUrl(link)))

    def toggle(self, url):
        if url in self.bookmarks:
            self.bookmarks.remove(url)
        elif url:
            self.bookmarks.append(url)
        self.changed()

    def snapshot(self):
        rules = self.browser.guard.rules
        return dict(bookmarks=self.bookmarks, tabs=[],
                    block=sorted(rules.block), allow=sorted(rules.allow))

    def choose(self, data, importing):
        dialog = QDialog(self.browser)
        dialog.setWindowTitle("Import Finch Feather" if importing else "Export Finch Feather")
        dialog.resize(630, 460)
        layout = QVBoxLayout(dialog)
        info = QLabel("Allow entries weaken blocking. "
                      "Selections merge for this session only. Export again to keep changes."
                      if importing else "Allowed domains require selection. Review paths for private information. Queries and fragments are removed, so some pages may reopen differently. "
                      "Keep your passphrase safe. Finch cannot recover it.")
        info.setWordWrap(True)
        layout.addWidget(info)
        items = QListWidget()
        layout.addWidget(items)
        rows = []
        for key, label in (("bookmarks","Bookmark"), ("allow","Allow"), ("block","Block")):
            for value in data[key]:
                item = QListWidgetItem(f"{label}    {value}", items)
                item.setToolTip(value)
                item.setCheckState(Qt.CheckState.Checked if key in ("bookmarks","block")
                                   else Qt.CheckState.Unchecked)
                rows.append((key, value, item))
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        actions.button(QDialogButtonBox.StandardButton.Ok).setText("Import selected" if importing else "Continue")
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        selected = {key: [] for key in CAPS}
        if dialog.exec():
            for key, value, item in rows:
                if item.checkState() == Qt.CheckState.Checked:
                    selected[key].append(value)
        dialog.deleteLater()
        return selected if any(selected.values()) else None

    def apply(self, data):
        validate(data)
        self.bookmarks = list(dict.fromkeys(self.bookmarks + data["bookmarks"]))
        for key in self.extra:
            self.extra[key].update(data[key])
            getattr(self.browser.guard.rules, key).update(data[key])
        if self.baseline is None:
            self.checkpoint()
        else:
            self.changed()

    def install_local(self):
        from deployment import convert
        if QMessageBox.question(self.browser, "Install Finch locally?",
            "Copy the portable lists, preferences and saved Feathers to this computer? "
            "Save a startup Feather first if you want to keep unsaved bookmarks. "
            "This window will remain portable.", QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
            self.settings.sync()
            convert(self.browser)

    def transfer(self, importing, startup=False):
        def ask(label):
            return QInputDialog.getText(self.browser, "Finch Feather", label, QLineEdit.EchoMode.Password)
        try:
            if importing:
                if startup:
                    path = str(self.browser.data_dir / "Startup.finch")
                else:
                    path, _ = QFileDialog.getOpenFileName(self.browser, "Import Finch Feather", "", "Finch Feathers (*.finch)")
                if not path:
                    return
                password, ok = ask("Unlock startup Feather or cancel for a private session" if startup else "Enter the Feather passphrase")
                if not ok:
                    return
                with Path(path).open("rb") as f:
                    data = self.choose(unlock(f.read(LIMIT+1), password), True)
                if data:
                    self.apply(data)
                    QMessageBox.information(self.browser, "Finch Feather imported", "Merged into this session. Refresh existing tabs for filter changes.")
            else:
                data = self.choose(self.snapshot(), False)
                if not data:
                    return
                password, ok = ask("Choose a unique passphrase (12+ characters)")
                if not ok:
                    return
                repeat, ok = ask("Confirm passphrase")
                if not ok:
                    return
                if repeat != password:
                    raise ValueError("Passphrases did not match.")
                blob = seal(data, password)
                if startup:
                    target = self.browser.data_dir / "Startup.finch"
                    if target.exists() and QMessageBox.question(self.browser, "Replace startup Feather?",
                            "Replace your previous encrypted startup snapshot?", QMessageBox.StandardButton.Yes |
                            QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
                        return
                    path = str(target)
                else:
                    path, _ = QFileDialog.getSaveFileName(self.browser, "Export Finch Feather", "My Feather.finch", "Finch Feathers (*.finch)")
                if path:
                    if not path.lower().endswith(".finch"):
                        raise ValueError("Save with the .finch extension.")
                    if self.recovery and Path(path).resolve() == self.recovery.path.resolve():
                        raise ValueError("Choose a separate file for manual exports.")
                    save(path, blob)
                    self.checkpoint()
                    QMessageBox.information(self.browser, "Finch Feather exported", "Encrypted Feather saved. Keep a separate backup before rebuilding.")
                    return True
        except (ImportError, OSError, ValueError) as exc:
            QMessageBox.warning(self.browser, "Feather transfer failed", str(exc))
