# Finch CEF experiment for Windows x64

This is a limited compatibility test. Keep the Qt build for everyday use.
The two test modes share no profile with Qt. Never enter passwords or codes.
The prototype has no vault, Feathers, bookmark management, general navigation,
installer or updater. No identity data is migrated.

## Reproduce

Use the official [CEF Windows x64 archive index](https://cef-builds.spotifycdn.com/index.json).
The trial used the standard distribution for
158.0.7+g8900448+chromium-158.0.8127.108. The downloaded tar.bz2 had SHA-256
8053A019ECEE15F7C0BB45BDD5D9A9B2176409FEC18B47CE5679181F0EF92E53.
Unpack the archive next to the checkout as cef158 with CMakeLists.txt at its root.
Use MSVC 2022 x64 with ATL and the Windows SDK, CMake and Ninja on PATH.
Set FINCH_PYTHON to a Python 3.12 interpreter with the repository requirements.
The default paths in the commands use the existing Finch build tools.
PyQt is used only to import the shared local HTML fixture in the Python process.
The separate browser process renders and decodes using libcef.

    cef\build.cmd
    cef\trial.cmd sandbox
    cef\trial.cmd media
    cef\trial.cmd twitch

The launcher runs the CEF bootstrap and the Finch policy service together.
Launching the EXE directly is unsupported. Build output, SDK and logs stay local.
A media exit of 1 means at least one clip failed, 2 means the run was incomplete.
The sandbox check reports the media exit separately. The Twitch command only
indicates whether the page loaded and the window closed normally. Observe the
result of Continue manually and close the window within three minutes.

## Isolation and limits

The build requires the CEF Windows sandbox bootstrap. The host rejects a missing
sandbox handle or a persistent request context. Each run uses a new temporary
root for CEF installation state. The host disables command-line settings and
rejects popups, downloads and permission prompts. Only the local data page or
the www.twitch.tv HTTPS origin is permitted at the top level.

The browser sends resource URLs and types through local process pipes to
Finch's adblock-rust rules. The policy uses the fixed Twitch login page as the
first party and the repository filter lists. This is a single-site approximation.
There is no remote debugging listener. The launcher prints aggregate blocking
counts and HTTP statuses for the authentication host. It does not print URLs,
headers, form values, cookies or response bodies. No browser identity override.
These checks do not establish complete privacy or security parity with Qt.

## Observations

On Windows 11, the observed renderer integrity RID was 0. The private context
reported an empty cache path. The tester reported reaching a password prompt
after Continue. HTTP 400 was also observed on the authentication host.
A status alone cannot establish which step failed. Full login was not verified.

The same muted clips used in Qt required elapsed playback, decoded audio bytes
and video frames where applicable. WebM VP9/Opus passed. MP4 H.264/AAC,
HE-AAC v2 via Media Source Extensions and fragmented H.264/AAC via Media
Source Extensions were unsupported. No fallback player or external codec was
used. Resolve these failures before considering a migration.
