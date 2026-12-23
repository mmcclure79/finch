# Finch 0.8.0 development build 3

Finch uses Qt WebEngine for all web playback. The former local player and its download controls are removed. Existing files in Finch Data/Codecs are ignored. Opening a page requires no separate player or codec activation.

## Native builds

Use a separate, disposable Qt 6.12.1 release SDK **without a preinstalled WebEngine** for each platform. The build installs into that SDK. Supply the corresponding full Qt WebEngine 6.140.1 source tree with Chromium and the prerequisites listed at https://doc.qt.io/qt-6/qtwebengine-platform-notes.html. Use Python 3.12, Ninja, CMake and a graphical user session. Plan for a large Chromium build with ample memory and disk. Use an x64 Visual Studio developer terminal on Windows, Xcode on Apple Silicon and a compatible Linux x64 toolchain. Run on each target natively.

    python build_desktop.py --sdk /path/to/qt --source /path/to/qtwebengine --work /empty/build/folder --jobs 4

The builder requests Qt's proprietary codec feature and bundled FFmpeg. It uses PyQt bindings without the default Qt wheels. Only a passing build goes into the verified directory. The Windows executable, macOS application or Linux folder provides Finch's existing portable and install choices. Sign and notarize as appropriate before distribution. Review codec distribution rights and engine security updates separately before release. The pinned versions match the existing development bindings and do not guarantee current security coverage.

## Verification

Playback runs local synthetic tests for WebM, MP4, HE-AAC v2 via Media Source Extensions and fragmented H.264/AAC via Media Source Extensions. Each clip must finish decoding with audio data and each video must produce frames. Run Finch --check-playback for an exit code suitable for build verification. Keep the sandbox enabled. The normal pip requirements are suitable for UI development but the standard wheels fail the media gate.

Before release also verify real sound, seeking, autoplay policy, acceleration and software fallback on each OS. Check signed-in TikTok video and comments independently, including with ad blocking enabled. No DRM support is implied.
