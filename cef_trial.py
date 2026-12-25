"""Windows CEF trial. Only the fixed Twitch URL or local decoding fixture is allowed."""
import argparse
import base64
import json
import os
import struct
import subprocess
import tempfile
import threading
from urllib.parse import urlsplit

from rules import Rules, ROOT, CEF_BUNDLE

LOGIN = "https://www.twitch.tv/login"
LIVE = "https://www.twitch.tv/directory/all"
TYPES = "document subdocument stylesheet script image font other object media script script other image xmlhttprequest ping script".split()


LABELS = ("WebM VP9/Opus", "MP4 H.264/AAC", "MSE HE-AAC v2", "MSE H.264/AAC")


def media():
    from media_samples import WEBM, MP4, HE_AAC, AVC_STREAM
    clips = [
        ("video/webm", WEBM, False),
        ("video/mp4", MP4, False),
        ('video/mp4; codecs="mp4a.40.29"', HE_AAC, True),
        ('video/mp4; codecs="avc1.42C00A, mp4a.40.2"', AVC_STREAM, False),
    ]
    template = (ROOT / "cef/media.html").read_text(encoding="utf-8")
    html = template.replace("FINCH_FIXTURES", json.dumps(clips))
    return "data:text/html;base64," + base64.b64encode(html.encode()).decode()


def passed(label, stats):
    status, ms, audio_bytes, samples, frames = stats
    audio_only = label == "MSE HE-AAC v2"
    return (status == "Ended" and ms >= (1900 if audio_only else 950)
            and audio_bytes > 0 and samples > 0 and (audio_only or frames >= 15))


def run(mode, *, variant=None, check_host=None):
    offline = mode == "media"
    policy = Rules()
    live = mode == "live"
    url = media() if offline else LIVE if live else LOGIN
    playlists = segments = 0
    verified = False
    result = None
    loaded = False
    private = False
    blocked = 0
    with tempfile.TemporaryDirectory(prefix="FinchCEF-") as root:
        variant = variant or os.environ.get("FINCH_CEF_VARIANT", "stock")
        output = {"stock": "build", "codecs": "build/codecs"}[variant]
        exe = ROOT / "cef/FinchCEF.exe" if CEF_BUNDLE else ROOT / output / "Release/FinchCEF.exe"
        print("Testing", exe, flush=True)
        with subprocess.Popen([exe], cwd=exe.parent, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
            timeout = threading.Timer(35 if offline else 180, proc.kill)
            timeout.start()
            try:
                while size := proc.stdout.read(4):
                    n, = struct.unpack("<I", size)
                    if n > 4194304:
                        raise ValueError("Bad message size")
                    msg = proc.stdout.read(n).decode()
                    reply = "deny"
                    if msg == "root":
                        reply = root
                    elif msg == "private":
                        private = True
                        print("In-memory CEF request context", flush=True)
                        reply = "ready"
                    elif msg == "start":
                        print("Sandbox bootstrap initialized", flush=True)
                        reply = url
                    elif msg.startswith("filter ") and not offline:
                        _, kind, target = msg.split(" ", 2)
                        typ = TYPES[int(kind)] if int(kind) < len(TYPES) else "other"
                        host = urlsplit(target).hostname
                        if host and not policy.blocked(host, target, url, typ):
                            reply = "allow"
                        else:
                            blocked += 1
                    elif msg == "cosmetics" and not offline:
                        selectors = json.dumps([s for s in policy.selectors(url) if not set('{}').intersection(s)])
                        reply = ("(()=>{const s=document.createElement('style');s.textContent=" +
                                 selectors + ".map(x=>x+'{display:none!important}').join('\\n');document.documentElement.appendChild(s)})()")
                    elif live and msg == "probe":
                        reply = (ROOT / "cef/live.js").read_text(encoding="utf-8")
                    elif live and msg == "playlist":
                        playlists += 1
                    elif live and msg == "segment":
                        segments += 1
                    elif live and msg.startswith("FinchLive:"):
                        fields = msg.partition(":")[2].split(",")
                        if len(fields) == 6 and all(x.isdecimal() for x in fields):
                            ms, frames, audio, samples, muted, ad = map(int, fields)
                            print("Live ms, frames, audio bytes, non-silent samples, muted, ad:",
                                  ms, frames, audio, samples, muted, ad, flush=True)
                            if ms >= 15000 and frames >= 150 and audio and samples and not ad:
                                verified = True
                                reply = "done"
                    elif msg == "loaded":
                        loaded = True
                        print("Choose a live channel." if live else "Twitch page loaded. Close the window after testing.", flush=True)
                    elif msg.startswith("status "):
                        print("Twitch authentication HTTP", int(msg.split()[1]), flush=True)
                    elif offline and msg.startswith("FinchResult:"):
                        # The host waits for this reply before closing its renderer.
                        if check_host:
                            check_host(proc.pid, exe)
                        rows = json.loads(msg.partition(":")[2])
                        result = []
                        for label, stats in zip(LABELS, rows, strict=True):
                            ok = passed(label, stats)
                            result.append(ok)
                            print(label, "PASS" if ok else "FAIL", stats[0],
                                  "%d ms, %d audio bytes, %d non-silent samples, %d frames"
                                  % tuple(stats[1:]), flush=True)
                    data = reply.encode()
                    proc.stdin.write(struct.pack("<I", len(data)) + data)
                    proc.stdin.flush()
            finally:
                proc.stdin.close()
                if proc.poll() is None:
                    proc.wait(timeout=10)
                timeout.cancel()
        print("CEF exit", proc.returncode, "blocked", blocked)
        if live:
            print("Playlist responses", playlists, "media responses", segments)
            if not verified:
                return 1
        if proc.returncode or not private or (not offline and not loaded) or (offline and not result):
            return 2
        return int(offline and not all(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["media", "twitch", "live"])
    raise SystemExit(run(parser.parse_args().mode))
