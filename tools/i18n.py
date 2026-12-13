#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Translation workflow for shell-tips (gettext).

    tools/i18n.py extract    # sources → po/shell-tips.pot
    tools/i18n.py update     # merge the template into po/*.po
    tools/i18n.py compile    # po/*.po → shell_tips/locale/<lang>/LC_MESSAGES/shell-tips.mo
    tools/i18n.py check      # fail if a .po file misses translations (used by the tests)

Texts are found as _("…") in shell_tips/*.py (read with ast) and as
say "…" / __shell_tips_say "…" in shell-tips.bash and install.sh.
Uses msgfmt when installed (package "gettext"); otherwise a small built-in
.mo writer. Standard library only.
"""

from __future__ import annotations

import ast
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PO_DIR = ROOT / "po"
DOMAIN = "shell-tips"
POT = PO_DIR / f"{DOMAIN}.pot"
LOCALE = ROOT / "shell_tips" / "locale"
SHELL_FILES = ("shell-tips.bash", "install.sh")
# say "text" or __shell_tips_say "text" (texts contain no $ or backslash escapes)
SAY = re.compile(r'(?:^|[\s;(&|$])(?:__shell_tips_)?say\s+"((?:[^"\\$]|\\.)*)"', re.M)


def po_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


# --------------------------------------------------------------------------
# Extract
# --------------------------------------------------------------------------

def extract() -> list[dict]:
    entries: dict[str, dict] = {}

    def add(msgid: str, ref: str) -> None:
        entries.setdefault(msgid, {"msgid": msgid, "plural": None, "refs": [], "comment": None})["refs"].append(ref)

    for path in sorted((ROOT / "shell_tips").glob("*.py")):
        rel = path.relative_to(ROOT)
        for node in ast.walk(ast.parse(path.read_text(), str(path))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_"
                    and len(node.args) == 1 and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                add(node.args[0].value, f"{rel}:{node.lineno}")
    for name in SHELL_FILES:
        text = (ROOT / name).read_text()
        for m in SAY.finditer(text):
            add(m.group(1).replace('\\"', '"'), f"{name}:{text.count(chr(10), 0, m.start(1)) + 1}")
    return sorted(entries.values(), key=lambda e: e["refs"][0])


def write_pot(entries: list[dict]) -> None:
    PO_DIR.mkdir(exist_ok=True)
    out = [
        f"# Translation template for {DOMAIN}.",
        f"# This file is distributed under the same license as the {DOMAIN} package.",
        'msgid ""', 'msgstr ""',
        '"Content-Type: text/plain; charset=UTF-8\\n"',
        '"Content-Transfer-Encoding: 8bit\\n"', "",
    ]
    for e in entries:
        out.append("#: " + " ".join(e["refs"]))
        if "{" in e["msgid"]:
            out.append("#, python-brace-format")
        out.append(f"msgid {po_quote(e['msgid'])}")
        out.append('msgstr ""')
        out.append("")
    POT.write_text("\n".join(out))


# --------------------------------------------------------------------------
# PO parsing / writing
# --------------------------------------------------------------------------

def parse_po(path: Path) -> tuple[dict, list[dict]]:
    """Returns (header fields, entries). Entries: {msgid, plural, msgstr: {i: text}, fuzzy}."""
    entries, cur, field = [], None, None

    def finish():
        if cur is not None and cur.get("msgid") is not None:
            entries.append(cur)

    for raw in path.read_text().splitlines() + [""]:
        line = raw.strip()
        if not line:
            finish()
            cur, field = None, None
            continue
        if cur is None:
            cur = {"msgid": None, "plural": None, "msgstr": {}, "fuzzy": False, "comments": []}
        if line.startswith("#"):
            if line.startswith("#,") and "fuzzy" in line:
                cur["fuzzy"] = True
            if line.startswith("#~"):
                cur["obsolete"] = True
            cur["comments"].append(raw)
            continue
        m = re.match(r'(msgid_plural|msgid|msgstr(?:\[(\d+)\])?)\s+(".*")$', line)
        if m:
            kind, idx, value = m.group(1), m.group(2), ast.literal_eval(m.group(3))
            if kind == "msgid":
                field = ("msgid",)
                cur["msgid"] = value
            elif kind == "msgid_plural":
                field = ("plural",)
                cur["plural"] = value
            else:
                field = ("msgstr", int(idx or 0))
                cur["msgstr"][int(idx or 0)] = value
        elif line.startswith('"') and field:
            value = ast.literal_eval(line)
            if field[0] == "msgstr":
                cur["msgstr"][field[1]] += value
            else:
                cur[field[0]] += value
    entries = [e for e in entries if not e.get("obsolete")]
    header = {}
    for e in entries:
        if e["msgid"] == "":
            for hl in e["msgstr"].get(0, "").splitlines():
                if ":" in hl:
                    k, v = hl.split(":", 1)
                    header[k.strip()] = v.strip()
    return header, [e for e in entries if e["msgid"] != ""]


def translations(path: Path) -> dict[str, str]:
    """msgid → msgstr of the finished (translated, not fuzzy) entries; used by the tests."""
    return {e["msgid"]: e["msgstr"][0] for e in parse_po(path)[1] if e["msgstr"].get(0) and not e["fuzzy"]}


def write_po(path: Path, header_text: str, entries: list[dict], template: list[dict]) -> None:
    by_key = {e["msgid"]: e for e in entries}
    out = [header_text.rstrip(), ""]
    for t in template:
        old = by_key.get(t["msgid"])
        out.append("#: " + " ".join(t["refs"]))
        flags = (["python-brace-format"] if "{" in t["msgid"] else []) + (["fuzzy"] if old and old["fuzzy"] else [])
        if flags:
            out.append("#, " + ", ".join(flags))
        out.append(f"msgid {po_quote(t['msgid'])}")
        out.append(f"msgstr {po_quote(old['msgstr'].get(0, '') if old else '')}")
        out.append("")
    path.write_text("\n".join(out))


def po_header_text(path: Path) -> str:
    """Everything up to and including the header entry."""
    out, in_header = [], False
    for line in path.read_text().splitlines():
        out.append(line)
        if line.startswith('msgid ""'):
            in_header = True
        elif in_header and not line.strip():
            break
    return "\n".join(out)


# --------------------------------------------------------------------------
# MO writing (GNU gettext binary format)
# --------------------------------------------------------------------------

def write_mo(path: Path, header: str, entries: list[dict]) -> None:
    pairs = [(b"", header.encode())]
    for e in entries:
        if e["fuzzy"] or not e["msgstr"].get(0):
            continue    # untranslated or fuzzy: fall back to English
        pairs.append((e["msgid"].encode(), e["msgstr"][0].encode()))
    pairs.sort()
    n = len(pairs)
    keys_off, vals_off = 7 * 4, 7 * 4 + n * 8
    data_off = vals_off + n * 8
    keys_tab, vals_tab, blob = [], [], b""
    for k, _v in pairs:
        keys_tab.append((len(k), data_off + len(blob)))
        blob += k + b"\0"
    for _k, v in pairs:
        vals_tab.append((len(v), data_off + len(blob)))
        blob += v + b"\0"
    out = struct.pack("<7I", 0x950412DE, 0, n, keys_off, vals_off, 0, 0)
    out += b"".join(struct.pack("<2I", *t) for t in keys_tab)
    out += b"".join(struct.pack("<2I", *t) for t in vals_tab)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(out + blob)


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def cmd_extract() -> int:
    entries = extract()
    write_pot(entries)
    print(f"{POT.relative_to(ROOT)}: {len(entries)} strings")
    return 0


def cmd_update() -> int:
    cmd_extract()
    template = extract()
    for po in sorted(PO_DIR.glob("*.po")):
        _header, entries = parse_po(po)
        write_po(po, po_header_text(po), entries, template)
        print(f"updated {po.relative_to(ROOT)}")
    return 0


def cmd_compile() -> int:
    for po in sorted(PO_DIR.glob("*.po")):
        mo = LOCALE / po.stem / "LC_MESSAGES" / f"{DOMAIN}.mo"
        mo.parent.mkdir(parents=True, exist_ok=True)
        if shutil.which("msgfmt"):
            subprocess.run(["msgfmt", "--check", "-o", str(mo), str(po)], check=True)
        else:
            text = po.read_text()
            header_entry = re.search(r'msgid ""\nmsgstr ""\n((?:".*"\n)*)', text)
            header = "".join(ast.literal_eval(l) for l in header_entry.group(1).splitlines()) if header_entry else ""
            write_mo(mo, header, parse_po(po)[1])
        print(f"{mo.relative_to(ROOT)}")
    return 0


def cmd_check() -> int:
    template = {e["msgid"] for e in extract()}
    ok = True
    for po in sorted(PO_DIR.glob("*.po")):
        _h, entries = parse_po(po)
        have = {e["msgid"]: e for e in entries}
        missing = [k for k in template if k not in have or not have[k]["msgstr"].get(0) or have[k]["fuzzy"]]
        for k in sorted(missing):
            print(f"{po.name}: missing/fuzzy: {k!r}")
        # The placeholders must survive the translation.
        for k in sorted(template & have.keys()):
            msgstr = have[k]["msgstr"].get(0, "")
            if msgstr and sorted(re.findall(r"\{[^}]*\}", k)) != sorted(re.findall(r"\{[^}]*\}", msgstr)):
                print(f"{po.name}: placeholders differ: {k!r}")
                ok = False
        ok &= not missing
    if ok:
        print("translations OK")
    return 0 if ok else 1


def main() -> int:
    commands = {"extract": cmd_extract, "update": cmd_update, "compile": cmd_compile, "check": cmd_check}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        print(__doc__)
        return 2
    return commands[sys.argv[1]]()


if __name__ == "__main__":
    sys.exit(main())
