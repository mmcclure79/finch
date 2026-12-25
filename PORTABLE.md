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
