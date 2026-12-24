"""Windows CEF trial. Only the fixed Twitch URL or local decoding fixture is allowed."""
import argparse
import base64
import json
import struct
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from rules import Rules, ROOT

LOGIN = "https://www.twitch.tv/login"
TYPES = "document subdocument stylesheet script image font other object media script script other image xmlhttprequest ping script".split()


def media():
    from media_check import PAGE
    html = PAGE.replace("window.results = values", "document.title = 'FinchResult:' + JSON.stringify(values)")
    return "data:text/html;base64," + base64.b64encode(html.encode()).decode()


def run(mode):
    offline = mode == "media"
    policy = Rules()
    url = media() if offline else LOGIN
    result = None
    loaded = False
    blocked = 0
    with tempfile.TemporaryDirectory(prefix="FinchCEF-") as root:
        exe = ROOT / "build/Release/FinchCEF.exe"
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
                        print("In-memory CEF request context", flush=True)
                        reply = "ready"
                    elif msg == "start":
                        print("Sandbox bootstrap initialized", flush=True)
                        reply = url
                    elif msg.startswith("filter ") and not offline:
                        _, kind, target = msg.split(" ", 2)
                        typ = TYPES[int(kind)] if int(kind) < len(TYPES) else "other"
                        host = urlsplit(target).hostname
                        if host and not policy.blocked(host, target, LOGIN, typ):
                            reply = "allow"
                        else:
                            blocked += 1
                    elif msg == "cosmetics" and not offline:
                        selectors = json.dumps([s for s in policy.selectors(LOGIN) if not set('{}').intersection(s)])
                        reply = ("(()=>{const s=document.createElement('style');s.textContent=" +
                                 selectors + ".map(x=>x+'{display:none!important}').join('\\n');document.documentElement.appendChild(s)})()")
                    elif msg == "loaded":
                        loaded = True
                        print("Twitch page loaded. Close the window after testing.", flush=True)
                    elif msg.startswith("status "):
                        print("Twitch authentication HTTP", int(msg.split()[1]), flush=True)
                    elif offline and msg.startswith("FinchResult:"):
                        result = json.loads(msg.partition(":")[2])
                        from media_check import LABELS
                        for label, status in zip(LABELS, result, strict=True):
                            print(label, status, flush=True)
                    data = reply.encode()
                    proc.stdin.write(struct.pack("<I", len(data)) + data)
                    proc.stdin.flush()
            finally:
                if proc.poll() is None:
                    proc.wait(timeout=10)
                timeout.cancel()
        print("CEF exit", proc.returncode, "blocked", blocked)
        if proc.returncode or (not offline and not loaded) or (offline and not result):
            return 2
        return int(offline and result != ["Passed"] * 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["media", "twitch"])
    raise SystemExit(run(parser.parse_args().mode))
