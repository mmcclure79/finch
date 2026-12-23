"""Regression coverage for the legacy /ads/ regex in saved profiles."""
from pathlib import Path
from tempfile import TemporaryDirectory

from rules import Rules


def check(rules):
    source = "https://www.google.com/"
    host = "www.gstatic.com"
    script = "https://www.gstatic.com/og/_/js/k=og.asy/m=_ac,ada,lldp,qads,abld/exm=/d=1/"
    assert not rules.blocked(host, script, source, "script")
    assert not rules.blocked("cdn.example", "https://cdn.example/downloads/ui.js", source, "script")
    for kind in ("image", "script", "subdocument"):
        assert rules.blocked("cdn.example", "https://cdn.example/content/ads/banner", source, kind)
    assert rules.blocked("ads.doubleclick.net")


check(Rules())
with TemporaryDirectory() as folder:
    profile = Path(folder)
    (profile / "domains.txt").write_text("doubleclick.net\n", encoding="utf-8")
    (profile / "allow.txt").touch()
    legacy = "/ads/$script,image,subdocument\n||custom.example^$script\n"
    saved = profile / "filters.txt"
    saved.write_text(legacy, encoding="utf-8")
    rules = Rules(profile=profile)
    check(rules)
    assert rules.blocked("custom.example", "https://custom.example/app", "https://site.example/", "script")
    assert saved.read_text(encoding="utf-8") == legacy
print("PASS")
