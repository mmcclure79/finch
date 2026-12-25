"""Build the Windows CEF host. Use --sdk, --source and --work for legacy Qt packaging."""
import argparse
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
WIN = sys.platform == 'win32'
MAC = sys.platform == 'darwin'
RUNTIME = ('6.12.1', '6.140.1', '158.0.8127.89')


def check_runtime(python):
    probe = ('from PyQt6.QtCore import qVersion; '
             'from PyQt6.QtWebEngineCore import qWebEngineVersion, '
             'qWebEngineChromiumSecurityPatchVersion; '
             'print(qVersion(), qWebEngineVersion(), qWebEngineChromiumSecurityPatchVersion())')
    actual = tuple(subprocess.check_output([python, '-c', probe], text=True).split())
    if actual != RUNTIME:
        raise SystemExit(f'Unexpected Qt, WebEngine or Chromium patch level: {actual}, expected {RUNTIME}')
    print('Qt, WebEngine and Chromium security patch level:', *actual)


def check_features(cache):
    if not re.search(r'^QT_FEATURE_webengine_proprietary_codecs:\w+=(ON|TRUE|1)$', cache, re.M):
        raise SystemExit('Qt did not enable proprietary codecs.')
    if not re.search(r'^QT_FEATURE_webengine_system_ffmpeg:\w+=(OFF|FALSE|0)$', cache, re.M):
        raise SystemExit('Could not confirm bundled FFmpeg.')


def release_config(cache):
    configs = re.search(r'^CMAKE_CONFIGURATION_TYPES:\w+=(.+)$', cache, re.M)
    if not configs:
        return 'Release'
    for name in ('Release', 'RelWithDebInfo'):
        if name in configs.group(1).split(';'):
            return name
    raise SystemExit('Qt SDK has no release configuration.')


def run(*args, cwd=ROOT):
    subprocess.run(list(map(str, args)), cwd=cwd, check=True)


def check_environment():
    if os.getenv('QTWEBENGINE_DISABLE_SANDBOX') or os.getenv('QTWEBENGINE_CHROMIUM_FLAGS'):
        raise SystemExit('Clear WebEngine overrides before building.')
    for key in ('QTWEBENGINEPROCESS_PATH', 'QTWEBENGINE_RESOURCES_PATH',
                'QTWEBENGINE_LOCALES_PATH', 'PYTHONPATH', 'QT_PLUGIN_PATH'):
        if os.getenv(key):
            raise SystemExit(f'Clear {key} to avoid loading an external runtime.')


def compile_engine(sdk, source, work, jobs):
    configure = sdk / 'bin' / ('qt-configure-module.bat' if WIN else 'qt-configure-module')
    if not configure.is_file() or not (source / 'src/3rdparty/chromium/BUILD.gn').is_file():
        raise SystemExit('Need a full Qt SDK and matching Qt WebEngine source including Chromium.')
    if not shutil.which('cmake') or not shutil.which('ninja'):
        raise SystemExit('Install CMake and Ninja on this build host.')
    work.mkdir(parents=True, exist_ok=True)
    cache_file = work / 'CMakeCache.txt'
    requested = release_config(cache_file.read_text(errors='replace')) if cache_file.exists() else 'Release'
    run(configure, source, '-webengine-proprietary-codecs', '--',
        f'-DPython3_EXECUTABLE={Path(sys.executable).as_posix()}',
        '-DQT_SHOW_EXTRA_IDE_SOURCES=OFF',
        f'-DCMAKE_BUILD_TYPE={requested}', '-DFEATURE_webengine_system_ffmpeg=OFF',
        '-DQT_BUILD_TESTS=OFF', '-DQT_BUILD_EXAMPLES=OFF', cwd=work)
    cache = cache_file.read_text(errors='replace')
    config = release_config(cache)
    # Qt's get_install_config uses CMAKE_BUILD_TYPE even with Ninja Multi-Config.
    # Keep ICU and locale paths aligned with the selected Chromium output.
    if config != requested:
        run('cmake', '-S', source, '-B', work, f'-DCMAKE_BUILD_TYPE={config}', cwd=work)
        cache = cache_file.read_text(errors='replace')
    check_features(cache)
    run('cmake', '--build', '.', '--config', config, '--parallel', jobs, cwd=work)
    run('cmake', '--install', '.', '--prefix', sdk, '--config', config, cwd=work)


def freeze(sdk, work):
    # Keep the stock PyQt Qt runtime wheels out of the build environment.
    env = work / 'python'
    if env.exists() or (work / "verified").exists():
        raise SystemExit('Use a fresh work folder for each packaging attempt.')
    venv.create(env, with_pip=True)
    python = env / ('Scripts/python.exe' if WIN else 'bin/python')
    def pip(*args):
        run(python, '-m', 'pip', 'install', *args)
    pip('PyInstaller>=6.16,<7', 'PyQt6-sip>=13.13,<14', 'adblock==0.6.0', 'cryptography>=45')
    pip('--no-deps', 'PyQt6==6.12.2', 'PyQt6-WebEngine==6.140.1')
    package = Path(subprocess.check_output([python, '-c',
        'import PyQt6; print(PyQt6.__path__[0])'], text=True).strip())
    # PyQt6 can install editor API files even with --no-deps.
    runtime = package / 'Qt6'
    if runtime.exists():
        if {p.name for p in runtime.iterdir()} != {'qsci'}:
            raise SystemExit(f'Unexpected Qt runtime in {runtime}')
        runtime.rename(package / 'editor-api')
    if WIN:
        run('cmd.exe', '/d', '/c', 'mklink', '/J', runtime, sdk)
    else:
        runtime.symlink_to(sdk, target_is_directory=True)
    check_runtime(python)
    subprocess.run([python, ROOT / "portable.py", "--check-playback"], cwd=ROOT, timeout=60, check=True)
    dist = work / 'candidate'
    options = ['--windowed'] if WIN or MAC else []
    if WIN:
        options += ['--icon', ROOT / 'Finch.ico']
    run(python, '-m', 'PyInstaller', '--onedir', '--name', 'Finch', *options,
        '--distpath', dist, '--workpath', work / 'freeze', '--specpath', work,
        '--paths', ROOT, ROOT / 'portable.py')
    app = dist / ('Finch.app' if MAC else 'Finch')
    root = app / 'Contents/MacOS' if MAC else app
    for file in ('IDENTITY.md', 'MEDIA.md', 'easylist.txt', 'easyprivacy.txt',
                 'filters.txt', 'Finch.png', 'Finch.ico', 'domains.txt', 'allow.txt', 'PORTABLE.md'):
        shutil.copy2(ROOT / file, root)
    shutil.copytree(ROOT / 'Feather', root / 'Feather', ignore=shutil.ignore_patterns('__pycache__'))
    if MAC:
        info = app / 'Contents/Info.plist'
        meta = plistlib.loads(info.read_bytes())
        meta.update(plistlib.loads((ROOT / 'packaging/Info.plist').read_bytes()))
        meta['CFBundleVersion'] = '8003'
        info.write_bytes(plistlib.dumps(meta))
        shutil.copy2(ROOT / 'Feather/Feather.icns', app / 'Contents/Resources')
        run('codesign', '--force', '--sign', '-', app)
    executable = root / ('Finch.exe' if WIN else 'Finch')
    subprocess.run([executable, '--check-playback'], cwd=root, timeout=60, check=True)
    subprocess.run([executable, '--self-test'], cwd=root, timeout=60, check=True)
    output = work / 'verified'
    output.mkdir()
    app.rename(output / app.name)
    print('Playback checks passed in both source and frozen builds.', output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cef-sdk', type=Path, help='Codec-enabled CEF SDK (default FINCH_CEF_SDK)')
    parser.add_argument('--sdk', type=Path)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--work', type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    if not any((args.sdk, args.source, args.work)):
        if not WIN:
            parser.error('CEF host builds currently require Windows x64. See MEDIA.md for Qt builds.')
        path = args.cef_sdk or os.environ.get('FINCH_CEF_SDK')
        if not path or not (Path(path) / 'Release' / 'libcef.dll').is_file():
            parser.error('Provide a codec-enabled --cef-sdk as described in cef/README.md')
        env = dict(os.environ, FINCH_CEF_SDK=str(Path(path).resolve()), FINCH_PYTHON=sys.executable)
        subprocess.run(['cmd.exe', '/d', '/c', r'cef\build.cmd'], cwd=ROOT, env=env, check=True)
        subprocess.run(['cmd.exe', '/d', '/c', r'cef\codecs.cmd', 'sandbox'], cwd=ROOT, env=env, check=True)
        raise SystemExit(0)
    if args.cef_sdk or not all((args.sdk, args.source, args.work)):
        parser.error('Legacy Qt builds require --sdk, --source and --work together without --cef-sdk.')
    check_environment()
    sdk, source, work = [p.resolve() for p in (args.sdk, args.source, args.work)]
    compile_engine(sdk, source, work / 'engine', args.jobs)
    freeze(sdk, work)
