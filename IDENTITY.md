# Finch Feathers

**One Finch. One security model. Any supported operating system.**

A Finch Feather is an encrypted .finch file. Under Identity, bookmark pages, then choose Export Finch Feather. Choose bookmarks, blocked domains and optional allowed domains. Web addresses omit query strings and fragments. Check paths for private information. Keep your passphrase safe, and test a backup before rebuilding a computer.

Use Identity → Import Finch Feather on the other computer. Review the selection before merging into the current session. Export again before exit to keep changes. There is no cloud sync or password recovery. Open tabs are never saved or restored, including on import from version 0.6. Cookies, history, passwords, form data and custom script or filter files are excluded.

## Optional file icons

Windows users can double-click Install Feather Icon.cmd after extracting Finch. This registers an icon for the current user, leaving other file associations alone. Use Remove Feather Icon.cmd to undo it. If necessary restart Explorer or sign out and back in.

Linux users can run sh Feather/feather.sh install in the extracted Finch folder. Use sh Feather/feather.sh remove to undo it. Requires shared-mime-info and an SVG-capable desktop.

On macOS the app declares the file type to Finder. Move Finch.app to Applications to help Finder discover it. Icon caching and existing file associations can affect display.

Icons identify the type only. Use Finch's Identity menu to import a file. Only open trusted Feathers. Version 1 uses Argon2id and AES-256-GCM. This prototype has not undergone a security audit.

## Optional reminders

Reminders are off by default. Identity → Multi-computer Feather reminders stores a yes/no preference for the current OS user. Turn it off to silence both the banner and exit prompt. With reminders enabled, Finch compares changes within the session after enabling or after the first Feather import or export. Five net changes to bookmarks or blocked domains, or one allowed domain change, trigger a suggestion. Reload edited domain files via the blocking counter. Dismiss to silence until the next export or session end. Export resets the comparison even if some entries were omitted. This does not synchronize computers.

## Crash recovery

Manual Export Finch Feather is always available. For an automatically updated copy, use Identity → Start crash recovery, choose a folder and confirm a unique passphrase. Each session creates a separate encrypted Feather immediately. Changes to bookmarks or loaded block and allow lists replace this session's copy atomically. All three lists are included. No tabs or credentials are included. If updating fails, Finch warns you and stops recovery.

Identity → Stop crash recovery leaves the last copy in the folder. Finch keeps the encryption key in memory while active and does not save the passphrase. Enable recovery again after restarting. After a crash use Identity → Import Finch Feather and select the latest recovery file. Review exceptions before restoring them. Back up to a separate drive to survive disk failure. A crash during a write may lose the last change. Keep dated manual copies for protection against accidental deletions.
