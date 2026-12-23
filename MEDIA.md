# Finch 0.8.0 development build 1

Choose **Playback** on the toolbar. Finch checks three muted synthetic clips in a separate view, without reading the current page, downloading components or opening a website. The short pattern may disappear before all tests finish. An unsupported result means the engine cannot handle the sample. An incomplete result or timeout needs investigation.

The development packages use the existing Qt runtime. Expect WebM to pass and MP4 and HE-AAC v2 to report unsupported. There is no new decoder in these builds. Do not use the older Linux lab engine for general browsing.

## Release checks

Run python portable.py --check-playback from source or ./Finch --check-playback from the Linux bundle. The process returns success only when all three clips complete. On Windows use the toolbar inside the running browser. On macOS use the toolbar or invoke the launcher in Contents/MacOS with the same flag.

1. Verify all three checks on a supported, security-patched engine with sandboxing enabled, on Windows x64, Linux x64 and macOS arm64. Confirm the decoder path independently before claiming OpenH264 support.
2. Verify normal playback, seeking, audio sync and signed-in comments separately. Recheck ad blocking, session cleanup and Feather restore in portable and installed modes.
3. Review codec redistribution rights and dependency notices before distributing a changed engine. Keep the production release on hold until validated.

The embedded fixtures in media_samples.py are one-second FFmpeg test patterns with a tone (H.264/AAC-LC and VP9/Opus), plus a fragmented MP4 containing two seconds of synthetic stereo HE-AAC v2 audio from fdkaac. The latter uses the MediaSource type video/mp4 with mp4a.40.29. Playback checks duration, video frames where applicable, and decoded audio bytes. The samples contain no user content.
