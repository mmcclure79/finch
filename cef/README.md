# Finch CEF development for Windows x64

CEF is the development engine for Finch. The Windows x64 source build is unsigned and has not had a production security review.
The tests share no profile with Qt. Never share passwords or codes with a tester.
The dedicated media and Twitch trials remain separate from the desktop UI.
The [Windows bundle](../PORTABLE.md) offers portable and per-user modes.
There is no automatic updater or migration from the Qt browser.

## Windows 11 standalone package

Build the codec-enabled CEF host first. Use x64 Python 3.12 with the project
requirements, PyInstaller 6 and NSIS 3. Use a new work directory each time.

    python package_cef.py --work C:\Finch\Browser\cef-package --sdk PATH_TO_CEF_SDK

The packager verifies libcef.dll against the supplied SDK, excludes Qt
WebEngine, and runs media and desktop diagnostics on the extracted runtime
and the single-file EXE. The mode test uses temporary application data and
a temporary shortcut directory. Only the CEF runtime folder receives the
CEF SDK's read/execute grant for restricted application packages.

## Windows desktop

Build the codec-enabled host below, then run `cef\desktop.cmd` on Windows x64.
Set FINCH_PYTHON to the Python interpreter with Finch's dependencies if the
default development environment is unavailable. Keep the launcher open.
Desktop uses Qt Widgets for the shell and CEF for web content. The shared
Python modules still require the Qt WebEngine imports. The development build has
its own settings, filter files and optional encrypted startup Feather under
`runtime/Finch Data`. Bookmarks are session-only unless exported. Use the
Feather menu to import selected entries. Review URL paths and exceptions.

Native tab windows share an in-memory CEF request context. The Windows
sandbox bootstrap, adblock-rust policy and permission restrictions remain
active. The pipe carries policy URLs and UI events. No remote debugging
listener or page-to-native scripting interface is enabled. User-initiated HTTP(S) links requesting a new window are checked against
popup rules and opened as independent Finch tabs without an opener. Automatic
popups, vault popups, downloads and web permissions are denied. Only HTTP and HTTPS browsing is supported.

### Click protection

Normal desktop tabs install a passive pointer listener at renderer context
creation. After a trusted primary press, a restriction can apply for up to
1.2 seconds. A new press in the same frame updates the classification.

- Text fields and near-invisible, positioned targets covering most of the
  viewport suppress popup requests and link-style top-level navigation.
- Ordinary content suppresses popups and cross-origin link navigation.
  Same-origin cards can still navigate within the tab.
- A link pointing within its own origin suppresses unexpected cross-origin
  popup requests from that frame while retaining normal navigation.
- Other links, buttons and recognized controls retain the existing filters.
  The listener checks ancestors, including controls containing nested icons.

Explicit navigation, form submissions, history and server redirects retain
the existing navigation checks. Unmarked custom controls, field pickers
and legitimate cross-origin popups can trigger false positives.

The private callback is held by the listener. It is not installed on the
window or made available as a page API. The signal carries no field values,
keystrokes, pointer coordinates, destination or field identifier. Only the
restriction category, deadline and source frame are needed for the decision. No click history is
saved. The vault and diagnostic windows do not enable the listener.

This is a heuristic. It cannot guarantee interception of delayed actions,
disguised controls, or sites that prevent
normal input handling. Existing URL filters and popup checks still apply.

### Site filters

On ext.to, clicks in the search field can launch unrelated affiliate sites.
The desktop policy blocks third-party popup tabs from that site, including
legitimate external new-tab links. The site also places hidden links to
rotating hosts and issues background requests to them. Finch filters
third-party scripts, frames, fetches and popup requests to four observed
hosts across sites, plus third-party popups to two affiliate endpoints.
Only on ext.to, a fallback rule filters third-party HTTPS fetches to
13-letter hostnames under .site or .space. This heuristic could block
an unrelated fetch matching the same pattern. It leaves first-party
search requests alone. The rules load on startup and filter reload without
editing existing profile files. They do not read search text or intercept
mouse events.

Passwords opens the native Finch Vault picker on supported top-level HTTPS
forms. An isolated world rechecks the original fields and origin at fill time.
Login fills only. The site can read the values and react to input events.
For username-first flows, Login also authorizes one password fill after a
trusted Continue click on the same form. The password must appear within
10 seconds in the same visible document and dialog. On accounts.google.com
only, a trusted Next click on the identifier page can also authorize a fresh
check of the password challenge in the same tab within 10 seconds. The
visible account must match the selected username (ignoring case). Finch
never submits the password. Other new pages, unfamiliar buttons or unclear
transitions require Passwords and Login again. The
selection lasts up to 60 seconds in the same tab and HTTPS origin. Switching
tabs or origins discards it. Regional storefronts need separate entries. The unlocked dialog closes after 30 seconds. Embedded forms,
ambiguous fields and forms with cross-origin actions are unsupported.
This unsigned development build has not been audited. Use test accounts only.

The Windows build expects the sibling Vault/Source and Vault/Build/build.py
under the common Finch workspace. Browser and manager share the storage module.
CMake reads Vault/Extension/chromium/login.js and verifies its hash against
cef-inputs.json. Set FINCH_VAULT_ROOT to override the Vault directory for CMake.
Run python test_cef_desktop.py for synthetic Vault and browser checks.
Add --online for a public form probe without credentials. Build the separate
test host with python build_vault_fixture.py and run
python test_vault_login.py --fixture for local synthetic HTTPS forms.

## Reproduce

Use the official [CEF Windows x64 archive index](https://cef-builds.spotifycdn.com/index.json).
The trial used the standard distribution for
158.0.7+g8900448+chromium-158.0.8127.108. The downloaded tar.bz2 had SHA-256
8053A019ECEE15F7C0BB45BDD5D9A9B2176409FEC18B47CE5679181F0EF92E53.
Unpack the archive next to the checkout as cef158 with CMakeLists.txt at its root.
Use MSVC 2022 x64 with ATL and the Windows SDK, CMake and Ninja on PATH.
Set FINCH_PYTHON to a Python 3.12 interpreter with the repository requirements.
The default paths in the commands use the existing Finch build tools.
The CEF trial imports the same synthetic samples as Qt from media_samples.py.
Its separate browser process renders and decodes using libcef.

    cef\build.cmd
    cef\trial.cmd sandbox
    cef\trial.cmd media
    cef\trial.cmd twitch

The launcher runs the CEF bootstrap and the Finch policy service together.
Launching the EXE directly is unsupported. Build output, SDK and logs stay local.
A media exit of 1 means at least one clip failed, 2 means the run was incomplete.
The sandbox check also requires a passing playback run. The Twitch command only
indicates whether the page loaded and the window closed normally. Observe the
result of Continue manually and close the window within three minutes.

## Integrated codecs on Windows x64

Start with a separate, short source path. Follow the
[CEF 8127 build instructions](https://github.com/chromiumembedded/cef/blob/8127/docs/branches_and_building.md).
The test used CEF commit 89004482e7003e635a6178275ac8c294c1512103,
Chromium 158.0.8127.108 and the depot_tools revision named in
CHROMIUM_BUILD_COMPATIBILITY.txt. Chromium was compiled with the VS 2026
Build Tools, ATL/MFC, SDK 28000 and Debugging Tools for Windows.
The host wrapper uses the VS 2022 compiler as in the stock experiment.

Before generating the CEF projects, set these variables in the build shell.
Use the upstream hooks and patches, including the matching PGO profiles.

    set DEPOT_TOOLS_WIN_TOOLCHAIN=0
    set GN_OUT_CONFIGS=Release_GN_x64
    set GN_DEFINES=is_official_build=true proprietary_codecs=true ffmpeg_branding=Chrome symbol_level=0

From chromium\src after generation, build the runtime and both bootstrap
targets. Use a new output directory for each SDK.

    autoninja -C out\Release_GN_x64 -j 10 cefclient bootstrap bootstrapc
    cd cef\tools
    python3 make_distrib.py --ninja-build --x64-build --minimal --allow-partial --no-symbols --no-archive --output-dir=C:\Finch\w\dist

From the Finch checkout, point FINCH_CEF_SDK at the extracted distribution
containing include, Release and Resources. The host builds into build\codecs.
The codec launcher selects that directory explicitly and never falls back to stock.

    set "FINCH_CEF_SDK=C:\Finch\w\dist\cef_binary_158.0.7+g8900448+chromium-158.0.8127.108_windows64_minimal"
    cef\build.cmd
    cef\codecs.cmd sandbox
    cef\codecs.cmd media

The offline page captures only the synthetic elements' audio tracks and
counts non-silent PCM samples. Video callbacks count frames sent for presentation.
Each clip must end, meet its time threshold and produce decoded audio bytes
and non-silent samples. Each video must present at least 15 frames.
No microphone or system audio capture is used. These checks do not exercise
physical speakers or DRM. Review codec distribution rights before redistribution.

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

## Stock CEF observations

On Windows 11, the observed renderer integrity RID was 0. The private context
reported an empty cache path. The tester reported reaching a password prompt
after Continue. HTTP 400 was also observed on the authentication host.
A status alone cannot establish which step failed. Full login was not verified.

The same muted clips used in Qt required elapsed playback, decoded audio bytes
and video frames where applicable. WebM VP9/Opus passed. MP4 H.264/AAC,
HE-AAC v2 via Media Source Extensions and fragmented H.264/AAC via Media
Source Extensions were unsupported. No fallback player or external codec was
used.

## Local codec build observations

Two fresh private runs on Windows 11 produced the same results. The browser
reported an in-memory request context and each observed renderer had integrity
RID 0. The deployed libcef.dll matched the local build by SHA-256.

| Clip | Elapsed ms | Decoded audio bytes | Non-silent samples in channel 1 | Presented frames |
| --- | ---: | ---: | ---: | ---: |
| WebM VP9/Opus | 1008 | 9153 | 47013 | 15 |
| MP4 H.264/AAC | 1000 | 8983 | 43203 | 15 |
| MSE HE-AAC v2 | 2176 | 9307 | 98157 | Audio only |
| MSE H.264/AAC | 1023 | 9298 | 47447 | 15 |

All clips ended. These results cover local browser decoding only.

## Twitch test with integrated codecs

Run the following commands separately. Each starts a fresh temporary session
with the same network filters, sandbox and permission restrictions.

    cef\codecs.cmd twitch
    cef\codecs.cmd live

The first opens the Twitch login page. Only the account owner should interact
with the form. This dedicated trial is unsigned and has no general address bar or
vault. Stop at the password prompt for routine compatibility checks. HTTP
statuses alone cannot prove authentication. Close the window before starting
the signed-out playback trial.

The second opens the public Twitch directory. Choose a live stream, start
playback and enable player sound if desired. The separate live probe counts
presented video frames, decoded audio bytes and non-silent samples in memory.
It uses the page title for numeric results. No screen or system audio recording
is required. The three-minute timeout is a safety limit. The probe is a
diagnostic for this website, not a trusted verification of arbitrary content.
Confirm the stream and speaker output manually. The ad label is a heuristic.

In the Windows x64 trial with CEF 158.0.7 the account owner confirmed a password
prompt without a warning and successful sign-in despite HTTP 400 and 200
responses from the authentication host. The session blocked 12 requests.
The first channel was offline. In a fresh session a user-selected live stream
played for 16,016 ms with 958 frame callbacks, 261,679 decoded audio bytes
and 763,083 non-silent samples. The user confirmed moving video and audible
sound. The session blocked 16 requests. Signed-in streaming, session persistence
and other websites were not tested.
