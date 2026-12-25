# Finch

**One Finch. One security model. Any supported operating system.**

Click ☆ beside the address bar or press Ctrl+D (Command+D on macOS) to toggle a bookmark. The arrow beside the star opens the bookmark list. Finch saves only the address up to the query and fragment, so some links may reopen differently.

Bookmarks stay in memory. Before quitting, choose **Identity → Save startup Feather** to keep a passphrase-protected snapshot. Unlock it on your next launch and review the entries to restore. Save again after changes. See [Finch Feathers](IDENTITY.md) and [deployment options](PORTABLE.md).

## Browser engine

**Chromium Embedded Framework (CEF) is the official engine for new Finch development.** Windows x64 source builds default to CEF with integrated H.264/AAC. Qt Widgets provides the interface. The shared modules still import Qt WebEngine for legacy builds.

See the [CEF guide](cef/README.md) for the codec-enabled SDK, sandbox checks and build prerequisites. The [Windows standalone package](PORTABLE.md) supports portable and per-user installation. Automatic updates and native Linux and macOS CEF hosts are pending. Existing Qt packages and profiles remain separate.

## Linux and macOS (legacy Qt)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python finch.py
```

## Windows PowerShell

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe build_desktop.py --cef-sdk C:\path\to\codec-enabled-CEF-SDK
.venv\Scripts\python.exe finch.py
```

The Windows build checks renderer integrity and actual playback. Run `python finch.py --check-playback` to repeat playback checks. CEF uses `runtime/Finch Data`. Use `python finch.py --qt` for explicit Qt testing.

Use Ctrl+L to enter an address, Ctrl+T to open a tab and Ctrl+W to close one. Bare domains use HTTPS. Search terms go to DuckDuckGo. All tabs share an off-the-record profile until exit. No saved logins or download manager. This prototype has not been security reviewed. Keep the Chromium sandbox enabled for browsing.

## Filtering

Use Identity → Open Finch Data folder to edit domains.txt, allow.txt and filters.txt. Click the blocking counter to reload and refresh open pages. Finch uses the adblock-rust Python binding with bundled EasyList and EasyPrivacy snapshots. See [attribution and limitations](changes.txt).

## Development

Choose Run portable for legacy Qt source development. Installation requires a packaged runtime. Run test_bookmarks.py and the other test_*.py scripts individually with your virtual environment interpreter on a desktop. Use a disposable test account. Tests may simulate clipboard changes.

For legacy Qt packaging, the Linux build script requires PyInstaller. windows.nsi packages a staged dist/windows folder containing the embedded Python runtime, dependencies, launcher and browser files. The launcher source and macOS bundle templates live in packaging/. Generated runtimes, downloads, user preferences and encrypted Feathers do not belong in Git. Distribute binaries as separate release assets.
