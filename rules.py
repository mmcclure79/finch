import adblock
import sys
import re
from pathlib import Path

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


CEF_BUNDLE = getattr(sys, "frozen", False) and (ROOT / "cef/FinchCEF.exe").is_file()


def parse(lines):
    for line in lines:
        fields = line.partition("#")[0].lower().split()
        if fields and fields[0] in {"0.0.0.0", "127.0.0.1", "::", "::1"}:
            fields.pop(0)
        elif len(fields) != 1:
            continue
        for field in fields:
            name = field.rstrip(".")
            if re.fullmatch(r"(?:[a-z0-9_-]+\.)+[a-z0-9_-]+", name):
                yield name


class Rules:
    def __init__(self, folder=ROOT, extra="", profile=None):
        profile = profile or folder
        def read(file):
            with (profile / file).open(encoding="utf-8-sig") as lines:
                return set(parse(lines))
        self.block = read("domains.txt")
        self.allow = read("allow.txt")

        filters = adblock.FilterSet()
        popup_rules = []
        classes, ids = set(), set()
        self.lines = 0
        for name in ("easylist.txt", "easyprivacy.txt", "filters.txt"):
            data = ((profile if name == "filters.txt" else folder) / name).read_text(encoding="utf-8-sig")
            if name == "filters.txt":
                # Older profiles copied a regex matching "ads" anywhere in a URL.
                data = re.sub(r"(?m)^/ads/\$script,image,subdocument$",
                              "/ads/*$script,image,subdocument", data)
                data += "\n" + extra
            filters.add_filter_list(data)
            # This binding lacks a popup request type. Isolate explicit popup
            # rules in their own engine using script as a supported type.
            for line in data.splitlines():
                pattern, _, options = line.rpartition("$")
                parts = options.split(",")
                if "popup" in parts and pattern and not pattern.startswith("!"):
                    keep = [p for p in parts if p.startswith("domain=") or p in
                            ("third-party", "~third-party", "important", "match-case", "badfilter")]
                    popup_rules.append(pattern + "$script" + "".join("," + p for p in keep))
            self.lines += data.count("\n")
            for prefix, token in re.findall(r"^##([.#])([\w-]+)", data, re.M):
                (classes if prefix == "." else ids).add(token)
        popups = adblock.FilterSet()
        popups.add_filter_list("\n".join(popup_rules))
        self.popups = adblock.Engine(popups)
        self.engine = adblock.Engine(filters)
        self.generic = set(self.engine.hidden_class_id_selectors(list(classes), list(ids), set()))

    def override(self, host):
        host = host.lower().rstrip(".")
        match = False
        while host:
            if host in self.allow:
                return False
            match = match or host in self.block
            host = host.partition(".")[2]
        return True if match else None

    def blocked(self, host, url="", source="", resource="other"):
        decision = self.override(host)
        if decision is not None:
            return decision
        if not url or resource == "document":
            return False
        if resource == "popup":
            if self.popups.check_network_urls(url, source or url, "script").matched:
                return True
            resource = "other"
        return self.engine.check_network_urls(url, source or url, resource).matched

    def selectors(self, url):
        result = self.engine.url_cosmetic_resources(url)
        selectors = set(result.hide_selectors)
        if not result.generichide:
            selectors.update(self.generic)
        return list(selectors.difference(result.exceptions))
