# Finch 0.8.0 development build 2

Choose **Playback** on the toolbar. Finch checks three muted synthetic clips in a separate view, without reading the current page, downloading components or opening a website. The short pattern may disappear before all tests finish. An unsupported result means the engine cannot handle the sample. An incomplete result or timeout needs investigation.

The development packages use the existing Qt runtime. Expect WebM to pass and MP4 and HE-AAC v2 to report unsupported. The separate OpenH264 player does not change these Chromium results. Do not use the older Linux lab engine for general browsing.

## Release checks

Run python portable.py --check-playback from source or ./Finch --check-playback from the Linux bundle. The process returns success only when all three clips complete. On Windows use the toolbar inside the running browser. On macOS use the toolbar or invoke the launcher in Contents/MacOS with the same flag.

1. Verify all three checks on a supported, security-patched engine with sandboxing enabled, on Windows x64, Linux x64 and macOS arm64. Confirm the decoder path independently before claiming OpenH264 support.
2. Verify normal playback, seeking, audio sync and signed-in comments separately. Recheck ad blocking, session cleanup and Feather restore in portable and installed modes.
3. Review codec redistribution rights and dependency notices before distributing a changed engine. Keep the production release on hold until validated.

The embedded fixtures in media_samples.py are one-second FFmpeg test patterns with a tone (H.264/AAC-LC and VP9/Opus), plus a fragmented MP4 containing two seconds of synthetic stereo HE-AAC v2 audio from fdkaac. The latter uses the MediaSource type video/mp4 with mp4a.40.29. Playback checks duration, video frames where applicable, and decoded audio bytes. The samples contain no user content.

## Optional local video

Choose Playback → OpenH264 · Local video → Download and enable. Read Cisco’s license in the dialog. Finch retrieves the platform binary from ciscobinary.openh264.org over HTTPS, checks its SHA-256 and saves it under Finch Data/Codecs. Disable and remove deletes that platform’s library. Enabling again downloads it again. No codec is included in the installer.

Choose Play sample for the 15-frame pattern or Open local MP4 for a trusted file. This experimental player supports silent, constant frame rate, nonfragmented avc1 MP4 up to 256 MiB and 1920 × 1080. Timing is approximate. A separate process rechecks the library before decoding. It runs with your account privileges and is not an OS sandbox. No website can invoke this player through a Finch web API. It does not handle HTML video, Media Source Extensions, AAC, DRM or TikTok comments.

Binary source and filenames are listed at https://github.com/cisco/openh264/releases/tag/v2.7.0. The pins cover the decompressed libraries. Check upstream security updates before distribution.
