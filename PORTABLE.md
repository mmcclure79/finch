# Finch CEF for Windows 11 x64

Run the unsigned development EXE from a trusted writable local folder. The
bundle contains Python, Qt Widgets, the CEF browser, filters and media codecs.
It runs as the current user and unpacks to a temporary folder on each launch.
Allow 1 GiB of temporary disk space and another 1 GiB for installation.

- **Run portable** keeps settings, custom lists and exported startup data in
  `Finch CEF Data` beside the EXE. Move that folder with the EXE. Choose a
  private location. Anyone with write access there can change your filters.
- **Install locally** creates `%LOCALAPPDATA%\Programs\Finch CEF\Finch.exe`
  and a Finch CEF Start Menu shortcut. The installed browser runs directly
  with its own `Finch Data` subfolder. Existing installs are never overwritten.
- **Identity → Install Finch locally** also works during portable browsing.
  Export a startup Feather first to retain unsaved bookmarks. Installation
  copies preferences, three custom filter files and top-level .finch files.
  Tabs, session cookies, vault sessions and unrelated files are excluded.
  The two folders do not synchronize. Qt profiles remain separate.
- To remove the installed copy, close Finch and back up the installed data
  before removing the Finch CEF program folder and its shortcut. No automatic
  updater is included. Keep backups outside temporary extraction folders.

Use `--check-playback` for synthetic media and renderer integrity checks and
`--self-test` for the offline desktop test. Both return zero on success.
The desktop diagnostic uses a temporary profile and a loopback HTTP fixture.

# Legacy Qt deployment

These directions describe the Qt packages. The [CEF development build](cef/README.md) uses a separate data directory and does not include an installer.

## Finch 0.7

Choose Run portable to keep Finch Data next to the launcher or application. Keep that folder with the program when moving devices. The Windows EXE unpacks a temporary runtime on each portable launch. Allow about 700 MiB of temporary space plus space for any local installation. Run only a trusted copy in a writable folder.

Choose Install locally at launch, or Identity → Install Finch locally from the portable browser. Finch creates a separate per-user copy with the saved lists, reminder preference and .finch files at the top level of Finch Data. An existing installation is left untouched. Later edits do not sync. Start the installed copy via your applications menu or directly from the location below.

- Windows uses %LOCALAPPDATA%/Programs/Finch/Finch.exe
- macOS uses ~/Applications/Finch.app with settings under ~/Library/Application Support/FinchBrowser/Data
- Linux uses ~/.local/opt/Finch/Finch

Use Identity → Save startup Feather to save selected session bookmarks and rules before moving or installing. Unlock it and review the contents on subsequent launches, or cancel. Save again to update it. Open tabs, login sessions, passwords and unsaved changes do not migrate. Backups stored elsewhere remain separate. The reminder preference and custom text lists are plain files. Treat portable media as sensitive.

From earlier releases, import your previous Feather and save a startup Feather. Copy your custom domains.txt, allow.txt and filters.txt into Finch Data before installing and reload the lists. Set your reminder preference in the new copy. The launcher does not scan the computer for old profiles.

## Finch Vault in Windows CEF

Both modes use the current Windows user's encrypted %LOCALAPPDATA%\FinchVault\vault.fv.
Moving the portable executable or a Feather does not transfer your vault.
Use Passwords on a supported HTTPS sign-in page, then Manage logins to create
or edit the vault. Close the manager before unlocking in Finch. Choose a saved
account and click Login to fill. Submit on the website. For separate steps on the same page,
click Continue to allow one automatic password fill. On a new page or if the
password stays blank, choose Passwords and Login again. A different origin
requires a separate matching entry and unlock.
