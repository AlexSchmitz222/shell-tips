# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure logic of shell-tips.

Nothing in here touches the system: no os, sys, subprocess or file access.
Everything platform-specific comes in through the System protocol; system.py
implements it for the local machine, tests use a fake.

User-facing text is German on purpose; code and names are English.
"""

from __future__ import annotations

import difflib
import re
import shlex
import textwrap
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Callable, Protocol

# ---------------------------------------------------------------------------
# Format of data/tasks.txt and data/errors.txt.
#
#     # comment
#     [Title]
#     key = value
#     some command          # with explanation
# ---------------------------------------------------------------------------

@dataclass
class Entry:
    title: str
    values: dict[str, str] = field(default_factory=dict)
    commands: list[tuple[str, str]] = field(default_factory=list)


KEY_LINE = re.compile(r"^(keywords|hint|command|status)\s*=\s*(.*)$")


def parse(text: str) -> list[Entry]:
    entries: list[Entry] = []
    current: Entry | None = None
    for line in text.splitlines():
        line = line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = Entry(line[1:-1].strip())
            entries.append(current)
            continue
        if current is None:
            continue
        m = KEY_LINE.match(line.strip())
        if m:
            key, value = m.groups()
            # several "hint =" lines are joined
            if key == "hint" and key in current.values:
                current.values[key] += "\n" + value
            else:
                current.values[key] = value
            continue
        command, _, explanation = line.strip().partition(" # ")
        current.commands.append((command.strip(), explanation.strip()))
    return entries


# ---------------------------------------------------------------------------
# Search:  ? zip entpacken
# ---------------------------------------------------------------------------

STOPWORDS = set(
    """wie ich kann man mache macht machen eine einen einem einer ein der die das den dem des
    mit von vom zu zum zur in im auf an und oder mein meine meinen meinem meiner alle alles ist
    sind was wo welche welcher welches bitte will moechte moechten soll sollte ganz mal so es sich
    mir mich dir nach fuer bei geht gehts bekomme kriege lassen wird werden auch noch nur
    the a an how to do i of in on is my can""".split()
)

# German suffixes, longest first
SUFFIXES = ("ungen", "ung", "ern", "en", "er", "es", "em", "e", "n", "s", "t")


def normalize(text: str) -> list[str]:
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.findall(r"[a-z0-9]+", text)


def stem(word: str) -> str:
    """Very rough stemming: 'entpacke', 'entpacken', 'entpackt' -> 'entpack'."""
    for _ in range(2):
        for suffix in SUFFIXES:
            if word.endswith(suffix) and len(word) - len(suffix) >= 4:
                word = word[: -len(suffix)]
                break
        else:
            break
    return word


def word_score(query: str, candidates: set[str]) -> float:
    best = 0.0
    for k in candidates:
        if query == k:
            return 3.0
        shorter = min(len(query), len(k))
        # Prefix counts if little is left over ("install" ~ "installi"),
        # but not for compound words ("datei" in "dateirechte").
        if shorter >= 4 and abs(len(query) - len(k)) <= 3 and (query.startswith(k) or k.startswith(query)):
            best = max(best, 2.0)
        elif shorter >= 4 and k.startswith(query):  # unfinished word: "speich"
            best = max(best, 2.0)
        elif shorter >= 5 and difflib.SequenceMatcher(None, query, k).ratio() >= 0.85:
            best = max(best, 1.0)  # typo
    return best


def split_compound(word: str, known: set[str]) -> list[str]:
    """'dateirechte' -> ['datei', 'rech'] if both parts are known keywords."""
    if word_score(word, known) >= 2:
        return [word]
    for i in range(4, len(word) - 3):
        left, right = word[:i], word[i:]
        if left.endswith("s") and stem(left[:-1]) in known:  # linking s: "systemsprache"
            left = left[:-1]
        a, b = stem(left), stem(right)
        if a in known and word_score(b, known) >= 2:
            return [a, b]
    return [word]


def search(query: str, entries: list[Entry]) -> list[Entry]:
    return search_coverage(query, entries)[0]


def search_coverage(query: str, entries: list[Entry]) -> tuple[list[Entry], bool]:
    """Best entries, and whether they cover every word of the query."""
    index = []
    for e in entries:
        keywords = e.title + " " + e.values.get("keywords", "")
        index.append((e, {stem(w) for w in normalize(keywords)}))
    known = set().union(*(s for _, s in index)) if index else set()

    words: list[str] = []
    for w in normalize(query):
        if w not in STOPWORDS:
            words += split_compound(stem(w), known)
    words = list(dict.fromkeys(words))
    if not words:
        return [], False

    scored = []
    for e, stems in index:
        scores = [word_score(w, stems) for w in words]
        hits = sum(1 for s in scores if s > 0)
        if hits:
            scored.append((hits, sum(scores), e))

    if not scored:
        return [], False
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    best_hits, best_score, _ = scored[0]
    found = [e for hits, score, e in scored if hits == best_hits and score >= best_score * 0.75][:3]
    return found, best_hits == len(words)


# ---------------------------------------------------------------------------
# Splitting a bash command line into single commands.
# ---------------------------------------------------------------------------

OPERATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")"}
REDIRECTS = {">", ">>", "<", ">|", "&>", "&>>", ">&", "<<", "<<<"}


def quote(arg: str) -> str:
    """Quote for bash, but keep a leading ~/ working ('~/x' would not be expanded)."""
    if arg.startswith("~/") and len(arg) > 2:
        return "~/" + shlex.quote(arg[2:])
    return shlex.quote(arg)


@dataclass
class Part:
    """A single command from a line like 'sudo apt install x && ls'."""

    words: list[str]
    sudo: bool = False
    redirects: list[tuple[str, str]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.words[0] if self.words else ""

    @property
    def args(self) -> list[str]:
        return self.words[1:]

    @property
    def options(self) -> list[str]:
        return [a for a in self.args if a.startswith("-") and a != "-"]

    @property
    def operands(self) -> list[str]:
        """Arguments that are not options."""
        return [a for a in self.args if not a.startswith("-")]

    def has_option(self, *wanted: str) -> bool:
        for o in self.options:
            for w in wanted:
                if w.startswith("--"):
                    if o == w:
                        return True
                elif not o.startswith("--") and w.lstrip("-") in o[1:]:
                    return True
        return False

    def text(self) -> str:
        return " ".join(quote(w) for w in self.words)


def split_line(line: str) -> list[Part]:
    try:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = list(lexer)
    except ValueError:  # e.g. unclosed quotes
        tokens = line.split()

    parts: list[Part] = []
    current = Part([])
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in OPERATORS:
            if current.words:
                parts.append(current)
            current = Part([])
        elif t in REDIRECTS:
            target = tokens[i + 1] if i + 1 < len(tokens) else ""
            if current.words and current.words[-1].isdigit():
                current.words.pop()  # "2>" is read as "2" ">"
            if not target.startswith("&"):
                current.redirects.append((t, target))
            i += 1
        elif not current.words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            pass  # VAR=value before the command
        elif not current.words and t == "sudo":
            current.sudo = True
            # skip sudo's own options (sudo -E, sudo -u name)
            while i + 1 < len(tokens) and tokens[i + 1].startswith("-"):
                i += 1
                if tokens[i] in ("-u", "-g", "-C", "-D") and i + 1 < len(tokens):
                    i += 1
        else:
            current.words.append(t)
        i += 1
    if current.words:
        parts.append(current)
    return parts


# ---------------------------------------------------------------------------
# What the core needs from the platform.
#
# The core only talks to the system through this protocol. system.py
# implements it for Linux with apt; tests use a fake. Paths are plain strings,
# relative paths are relative to the user's current directory.
# ---------------------------------------------------------------------------

class System(Protocol):
    def expand(self, path: str) -> str:
        """Expand ~ like the shell does."""

    def exists(self, path: str) -> bool: ...

    def is_file(self, path: str) -> bool: ...

    def is_dir(self, path: str) -> bool: ...

    def list_dir(self, path: str) -> list[str]:
        """Names in a directory. May raise OSError."""

    def writable(self, path: str) -> bool: ...

    def executable(self, path: str) -> bool: ...

    def is_root(self) -> bool: ...

    def cwd(self) -> str: ...

    def env(self, name: str) -> str | None: ...

    def apt_cache(self, *args: str) -> str | None:
        """Output of `apt-cache args…`, or None if apt-cache is missing or fails."""

    def is_command(self, name: str) -> bool:
        """Is there a program with this name (in PATH)?"""

    def manual(self, name: str) -> tuple[str, bool] | None:
        """The man page as plain text, German if available: (text, is_german). None if there is none."""

    def has_german_manuals(self) -> bool:
        """Are German man pages installed (Debian/Ubuntu: manpages-de)?"""

    def apropos(self, words: list[str]) -> str | None:
        """Output of `apropos` for pages matching any of the words (German descriptions preferred)."""


# ---------------------------------------------------------------------------
# Smart checks after a failure.
#
# Each check gets one part of the command line, the exit status and the System
# adapter, and returns a hint – or None if it has nothing useful to say.
# Rule of thumb: only say something when we can be sure.
# ---------------------------------------------------------------------------

APT_SUBCOMMANDS = {
    "install", "reinstall", "remove", "purge", "update", "upgrade",
    "full-upgrade", "dist-upgrade", "autoremove", "autoclean", "clean",
}

FILE_COMMANDS = {
    "cat", "less", "more", "head", "tail", "nano", "vim", "vi", "cp", "mv", "rm", "ls",
    "chmod", "chown", "source", ".", "bash", "sh", "python3", "python", "file", "wc",
    "sort", "tar", "unzip", "xdg-open", "code", "gedit", "gnome-text-editor", "stat",
    "diff", "grep", "du", "md5sum", "sha256sum",
}

WRITE_COMMANDS = {"touch", "mkdir", "cp", "mv", "rm", "rmdir", "ln", "chmod", "chown", "tee", "sed"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def has_wildcards(arg: str) -> bool:
    return any(c in arg for c in "*?[]$`")


def parent(path: str) -> str:
    return str(PurePosixPath(path).parent)


def similar_names(system: System, arg: str, dirs_only: bool = False) -> list[str]:
    """Find names similar to a non-existing path in the same directory."""
    p = PurePosixPath(system.expand(arg.rstrip("/") or arg))
    folder = str(p.parent)
    try:
        names = [n for n in system.list_dir(folder) if not dirs_only or system.is_dir(str(p.parent / n))]
    except OSError:
        return []
    lower = {n.lower(): n for n in names}
    matches = difflib.get_close_matches(p.name.lower(), list(lower), n=3, cutoff=0.7)
    prefix = arg.rstrip("/")[: -len(p.name)] if p.name else ""
    return [prefix + lower[m] for m in matches]


def can_write(system: System, path: str) -> bool:
    """May the current user create or modify path?"""
    if system.exists(path):
        return system.writable(path)
    folder = PurePosixPath(path).parent
    while not system.exists(str(folder)) and folder != folder.parent:
        folder = folder.parent
    return system.writable(str(folder))


def tee_fix(p: Part, op: str, target: str) -> str:
    tee = "sudo tee -a" if op == ">>" else "sudo tee"
    return f"`{p.text()} | {tee} {quote(target)}`"


def blocked_redirect(system: System, p: Part) -> tuple[str, str] | None:
    for op, target in p.redirects:
        if op in (">", ">>", ">|") and target and not can_write(system, system.expand(target)):
            return op, target
    return None


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


def check_apt_without_sudo(p: Part, status: int, system: System) -> str | None:
    if p.name in ("apt", "apt-get") and not p.sudo and not system.is_root():
        if p.operands and p.operands[0] in APT_SUBCOMMANDS:
            return (
                f"Programme installieren/entfernen braucht Admin-Rechte:\n"
                f"`sudo {p.text()}`   (oder kurz: `sudo !!` = letzten Befehl mit sudo wiederholen)"
            )
    return None


def check_unknown_package(p: Part, status: int, system: System) -> str | None:
    if p.name not in ("apt", "apt-get") or not (p.sudo or system.is_root()):
        return None
    if not p.operands or p.operands[0] != "install":
        return None
    packages = [x for x in p.operands[1:] if "/" not in x and not x.endswith(".deb")]
    for package in packages:
        out = system.apt_cache("policy", package)
        if out is None:
            return None
        if "Candidate:" in out and "Candidate: (none)" not in out:
            continue
        # unknown package -> look for similar names
        names = (system.apt_cache("pkgnames", package[:2]) or "").split()
        suggestions = difflib.get_close_matches(package, names, n=3, cutoff=0.75)
        text = f"Ein Paket namens „{package}“ kenne ich nicht."
        if suggestions:
            text += " Meintest du: " + ", ".join(f"`{s}`" for s in suggestions) + "?"
        text += f"\nSuchen: `apt search {package}`   ·   Paketliste auffrischen: `sudo apt update`"
        return text
    return None


def check_sudo_redirect(p: Part, status: int, system: System) -> str | None:
    if not p.sudo or system.is_root():
        return None
    blocked = blocked_redirect(system, p)
    if blocked:
        op, target = blocked
        return (
            f"`sudo` gilt nicht für `{op}` – das Schreiben in die Datei macht deine Shell ohne Admin-Rechte.\n"
            f"So geht's: {tee_fix(p, op, target)}"
        )
    return None


def check_system_path(p: Part, status: int, system: System) -> str | None:
    if p.sudo or system.is_root():
        return None
    blocked = blocked_redirect(system, p)
    if blocked:
        op, target = blocked
        return (
            f"In „{target}“ darf nur der Admin schreiben. `sudo` vor dem Befehl hilft bei `{op}` nicht, aber das hier:\n"
            f"{tee_fix(p, op, target)}"
        )
    if p.name not in WRITE_COMMANDS:
        return None
    for arg in p.operands:
        path = system.expand(arg)
        if path.startswith("/") and not has_wildcards(arg) and not can_write(system, path):
            return f"Dort darf nur der Admin etwas ändern. Mit Admin-Rechten: `sudo {p.text()}`"
    return None


def check_cd(p: Part, status: int, system: System) -> str | None:
    if p.name != "cd":
        return None
    targets = p.operands
    if len(targets) > 1:
        joined = " ".join(targets)
        if system.is_dir(system.expand(joined)):
            return (
                f"Der Name enthält Leerzeichen. Setz ihn in Anführungszeichen: `cd {quote(joined)}`\n"
                f"Noch einfacher: die ersten Buchstaben tippen und Tab drücken – bash ergänzt den Rest."
            )
        return None
    if not targets or has_wildcards(targets[0]):
        return None
    target = targets[0]
    path = system.expand(target)
    if system.is_file(path):
        return (
            f"„{target}“ ist eine Datei, kein Ordner.\n"
            f"Anzeigen: `less {quote(target)}`   ·   mit passendem Programm öffnen: `xdg-open {quote(target)}`"
        )
    if system.is_dir(path):
        if not system.executable(path):
            return f"In „{target}“ darfst du nicht hinein. Inhalt mit Admin-Rechten anzeigen: `sudo ls {quote(target)}`"
        return None
    similar = similar_names(system, target, dirs_only=True)
    if similar:
        return f"Den Ordner „{target}“ gibt es nicht. Meintest du `cd {quote(similar[0])}`?"
    return f"Den Ordner „{target}“ gibt es nicht. Mit `ls` siehst du, was hier liegt (Tab ergänzt Namen automatisch)."


def check_rm_directory(p: Part, status: int, system: System) -> str | None:
    if p.name == "rm" and not p.has_option("-r", "-R", "--recursive"):
        for arg in p.operands:
            if system.is_dir(system.expand(arg)):
                return (
                    f"„{arg}“ ist ein Ordner. In den Papierkorb: `gio trash {quote(arg)}`\n"
                    f"Endgültig samt Inhalt löschen: `rm -r {quote(arg)}` (Vorsicht, kein Papierkorb!)"
                )
    if p.name == "rmdir":
        for arg in p.operands:
            path = system.expand(arg)
            if system.is_dir(path) and system.list_dir(path):
                return (
                    f"`rmdir` löscht nur leere Ordner, und „{arg}“ ist nicht leer.\n"
                    f"In den Papierkorb: `gio trash {quote(arg)}`   ·   endgültig: `rm -r {quote(arg)}`"
                )
    return None


def check_cp_directory(p: Part, status: int, system: System) -> str | None:
    if p.name != "cp" or p.has_option("-r", "-R", "-a", "--recursive", "--archive"):
        return None
    for arg in p.operands[:-1]:
        if system.is_dir(system.expand(arg)):
            return f"„{arg}“ ist ein Ordner. Ordner kopierst du mit `-r`: `cp -r {' '.join(quote(a) for a in p.args)}`"
    return None


def check_mkdir_parents(p: Part, status: int, system: System) -> str | None:
    if p.name != "mkdir" or p.has_option("-p", "--parents"):
        return None
    for arg in p.operands:
        if not system.exists(parent(system.expand(arg.rstrip("/")))):
            return f"Der Ordner darüber existiert noch nicht. Mit `-p` legt mkdir alle Zwischenordner an: `mkdir -p {quote(arg)}`"
    return None


def check_run_script(p: Part, status: int, system: System) -> str | None:
    name = p.name
    if status == 126 and "/" in name:
        path = system.expand(name)
        if system.is_dir(path):
            return f"„{name}“ ist ein Ordner. Hinein wechseln: `cd {quote(name)}`"
        if system.is_file(path) and not system.executable(path):
            return (
                f"„{name}“ darf noch nicht ausgeführt werden. Einmalig erlauben: `chmod +x {quote(name)}`\n"
                f"Danach klappt `{quote(name)}`. (Alternativ ohne chmod: `bash {quote(name)}`)"
            )
    if status == 127 and "/" not in name and system.is_file(name):
        text = f"Programme aus dem aktuellen Ordner startest du mit `./` davor: `./{name}`"
        if not system.executable(name):
            text += f"\nVorher einmal ausführbar machen: `chmod +x {quote(name)}`"
        return text
    return None


def check_suspended(p: Part, status: int, system: System) -> str | None:
    if status == 148:  # 128 + SIGTSTP (Ctrl+Z)
        return (
            "Strg+Z hält ein Programm nur an, es läuft noch im Hintergrund.\n"
            "Zurückholen: `fg`   ·   alle angehaltenen anzeigen: `jobs`   ·   wirklich beenden: Strg+C"
        )
    return None


def check_git_repo(p: Part, status: int, system: System) -> str | None:
    if p.name != "git" or not p.operands:
        return None
    if p.operands[0] in ("init", "clone", "config", "help", "version") or p.has_option("-C"):
        return None
    cwd = PurePosixPath(system.cwd())
    for d in (cwd, *cwd.parents):
        if system.exists(str(d / ".git")):
            return None
    return (
        "Hier ist kein Git-Repository. Wechsle in deinen Projektordner (`cd projekt`)\n"
        "oder leg hier ein neues an: `git init`"
    )


def check_pip(p: Part, status: int, system: System) -> str | None:
    is_pip = p.name in ("pip", "pip3") or (p.name.startswith("python") and p.args[:2] == ["-m", "pip"])
    if not is_pip or "install" not in p.operands or system.env("VIRTUAL_ENV"):
        return None
    return (
        "Ubuntu schützt sein eigenes Python vor pip. Je nachdem, was du vorhast:\n"
        "Programm (z. B. ein Werkzeug): `pipx install name`  (pipx gibt's mit `sudo apt install pipx`)\n"
        "Bibliothek fürs System: `sudo apt install python3-name`\n"
        "Eigenes Projekt: `python3 -m venv .venv && source .venv/bin/activate`, danach geht `pip install`"
    )


def check_file_typo(p: Part, status: int, system: System) -> str | None:
    if p.name not in FILE_COMMANDS:
        return None
    args = p.operands
    if p.name in ("cp", "mv"):
        args = args[:-1]  # the target may not exist yet
    if p.name == "grep":
        args = args[1:]  # first operand is the pattern
    if p.name in ("chmod", "chown"):
        args = args[1:]  # first the mode/owner, then files
    for arg in args:
        if has_wildcards(arg) or system.exists(system.expand(arg)):
            continue
        similar = similar_names(system, arg)
        if similar:
            return f"„{arg}“ gibt es nicht. Meintest du „{similar[0]}“?  (Tipp: Tab ergänzt Namen automatisch)"
    return None


SMART_CHECKS = [
    check_suspended,
    check_apt_without_sudo,
    check_unknown_package,
    check_sudo_redirect,
    check_system_path,
    check_pip,
    check_run_script,
    check_cd,
    check_rm_directory,
    check_cp_directory,
    check_mkdir_parents,
    check_git_repo,
    check_file_typo,
]


# ---------------------------------------------------------------------------
# Finding hints for a failed command line: smart checks + simple rules.
# ---------------------------------------------------------------------------

Warn = Callable[[str], None]


def simple_rules(p: Part, status: int, rules: list[Entry], warn: Warn) -> list[str]:
    """Rules from errors.txt: a pattern for the command + optional exit codes."""
    hints = []
    text = " ".join(p.words)
    for r in rules:
        pattern = r.values.get("command")
        if not pattern or "hint" not in r.values:
            continue
        codes = r.values.get("status", "").replace(",", " ").split()
        if codes and str(status) not in codes:
            continue
        try:
            if re.search(pattern, text):
                hints.append(r.values["hint"])
        except re.error:
            warn(f"shell-tips: ungültiges Muster in Regel [{r.title}]: {pattern}")
    return hints


def find_hints(line: str, status: int, system: System, rules: list[Entry], warn: Warn) -> list[str]:
    parts = split_line(line)
    if not parts:
        return []
    hints: list[str] = []
    # The last part of a line is usually the one that failed.
    for p in reversed(parts):
        for check in SMART_CHECKS:
            try:
                hint = check(p, status, system)
            except OSError:
                hint = None
            if hint:
                hints.append(hint)
        hints += simple_rules(p, status, rules, warn)
        if hints:
            break
    return list(dict.fromkeys(hints))[:2]


# ---------------------------------------------------------------------------
# Turning results into terminal text. Pure: returns strings, never prints.
#
# User-facing text is German on purpose; code and names are English.
# ---------------------------------------------------------------------------

class Style:
    def __init__(self, color: bool):
        self.color = color

    def __call__(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.color else text

    def commands(self, text: str) -> str:
        """Text in `backticks` is shown in color (without the backticks)."""
        return re.sub(r"`([^`]+)`", lambda m: self("36", m.group(1)), text)


def format_hint(s: Style, text: str) -> str:
    lines = text.strip().split("\n")
    out = [s("1;33", "💡 Tipp:") + " " + s.commands(lines[0])]
    out += ["         " + s.commands(line) for line in lines[1:]]
    return "\n".join(out)


def format_entry(s: Style, e: Entry) -> str:
    out = [s("1", "▸ " + e.title)]
    width = min(max((len(c) for c, _ in e.commands), default=0), 44)
    for command, explanation in e.commands:
        if explanation:
            out.append("    " + s("36", command.ljust(width)) + "   " + s("2", explanation))
        else:
            out.append("    " + s("36", command))
    for line in e.values.get("hint", "").split("\n") if e.values.get("hint") else []:
        out.append("    " + s("33", "↳ ") + s.commands(line))
    return "\n".join(out)


def clean_query(query: str) -> str:
    """'' for a query without any words, e.g. '? ?' – that is shown like a bare '?'."""
    return query.strip() if normalize(query) else ""


def format_search(s: Style, query: str, found: list[Entry], suggestions: list[Suggestion] = (),
                  width: int = 100) -> str:
    if not query:
        return "\n".join([
            "Frag einfach drauflos, z. B.:  " + s("36", "? zip entpacken") + "   "
            + s("36", "? speicherplatz") + "   " + s("36", "? programm installieren"),
            "Was shell-tips sonst noch kann: " + s("36", "shell-tips help"),
        ])
    if suggestions:
        col = max(len(x.name) for x in suggestions)
        lines = ["    " + s("36", x.name.ljust(col)) + "   " + _cut(x.summary, width - col - 7) for x in suggestions]
        lines.append(s("2", f"Mehr zu einem davon, z. B.: ? {suggestions[0].name}"))
        if not found:
            return "\n".join([f"Eine fertige Anleitung zu „{query}“ habe ich nicht. "
                              "Laut Handbuchseiten passen vielleicht:"] + lines)
        return "\n\n".join(format_entry(s, e) for e in found) + "\n\n" + "\n".join(
            [s("1", "Laut Handbuchseiten passen vielleicht auch:")] + lines)
    if not found:
        return "\n".join([
            f"Zu „{query}“ kenne ich noch nichts. Versuch andere Wörter, oder:",
            "    " + s("36", "apropos stichwort") + "   " + s("2", "durchsucht die (englischen) Handbuchseiten"),
            "    " + s("36", "shell-tips help") + "     " + s("2", "Hilfe zu shell-tips und eigene Einträge"),
        ])
    return "\n\n".join(format_entry(s, e) for e in found)


def format_help(s: Style, program_dir: str, own_dir: str, version: str) -> str:
    def row(command: str, text: str) -> str:
        return "  " + s("36", command.ljust(34)) + text

    def title(text: str) -> str:
        return "\n" + s("1", text)

    return "\n".join([
        f"{s('1', 'shell-tips')} {version} – kleine Hinweise für die bash, komplett offline",
        title("Nachschlagen"),
        row("? stichworte", "nachschlagen, wie etwas geht, z. B. ? zip entpacken"),
        row("? befehl", "Befehl erklären, mit allen Schaltern, z. B. ? tar"),
        row("? befehl -schalter …", "nur die benutzten Schalter erklären, z. B. ? tar -xzf a.tar.gz"),
        row("Strg+Leertaste", "beim Tippen: passende Befehle bzw. Schalter durchsuchen und in die"),
        row("", "Zeile übernehmen (wird nicht ausgeführt; Esc fertig, Strg+C abbrechen)"),
        row("shell-tips stichworte", "dasselbe wie ?"),
        row("shell-tips search stichworte", "dasselbe (ausführlich geschrieben)"),
        "  Erklärungen kommen aus den deutschen Handbuchseiten (Paket manpages-de), sonst den englischen.",
        "  Findet sich keine Anleitung, schlägt ? passende Befehle aus den Handbuchseiten vor.",
        title("Hinweise nach Fehlern"),
        "  Nach einem fehlgeschlagenen Befehl meldet sich shell-tips von selbst, wenn es etwas weiß.",
        row("shell-tips off", "Hinweise ausschalten (nur dieses Fenster)"),
        row("shell-tips on", "wieder einschalten"),
        row('shell-tips check --status N -- "befehl"', ""),
        row("", "Hinweis zu einem Befehl mit Exit-Code N holen"),
        row("", "(macht shell-tips sonst selbst, praktisch zum Ausprobieren)"),
        title("Einstellungen"),
        row("shell-tips greeting off", "kein Hinweis mehr beim Öffnen eines Terminals (dauerhaft)"),
        row("shell-tips greeting on", "Hinweis wieder anzeigen"),
        row("NO_COLOR=1", "Umgebungsvariable: Ausgabe ohne Farben"),
        title("Hilfe"),
        row("shell-tips help", "diese Hilfe (auch: shell-tips, -h, --help)"),
        title("Eigene Einträge"),
        f"  Leg Dateien im selben Format wie in {program_dir}/data an:",
        f"    {own_dir}/tasks.txt    (für ?)",
        f"    {own_dir}/errors.txt   (für Hinweise nach Fehlern)",
        "",
        "  Beispiel für tasks.txt:",
        "    [Bilder verkleinern]",
        "    keywords = bild foto verkleinern groesse resize",
        "    convert bild.jpg -resize 50% klein.jpg   # braucht: sudo apt install imagemagick",
        title("Entfernen"),
        row(quote(program_dir + "/install.sh") + " --uninstall", ""),
        row("", "nimmt shell-tips aus ~/.bashrc und löscht das Programm"),
    ])


# ---------------------------------------------------------------------------
# Explaining commands with their man pages:  ? tar   /   ? tar -xzf datei.tar.gz
#
# The adapter renders a man page as plain text (German if there is one).
# Here it is taken apart: name, summary, synopsis and every option with its
# description. Layout of rendered man pages: section titles at column 0,
# groups at column 3, option tags at column 7, descriptions deeper (14 or 15).
# ---------------------------------------------------------------------------

TAG_INDENT = 7
NAME_SECTIONS = {"BEZEICHNUNG", "NAME"}
SYNOPSIS_SECTIONS = {"ÜBERSICHT", "SYNOPSIS"}


@dataclass
class Option:
    tags: list[str]
    group: str = ""
    paragraphs: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    takes_arg: bool = False

    @property
    def tag(self) -> str:
        return " | ".join(self.tags)

    def full(self) -> str:
        return self.paragraphs[0] if self.paragraphs else ""

    def short(self) -> str:
        """First sentence of the description."""
        text = self.full()
        m = re.match(r"(.+?[.!?:;])(\s|$)", text)
        return m.group(1).rstrip(":;") if m else text


@dataclass
class ManPage:
    name: str
    german: bool = True
    summary: str = ""
    synopsis: str = ""
    options: list[Option] = field(default_factory=list)

    @property
    def title(self) -> str:
        return self.name.replace("-", " ", 1) if self.name.count("-") == 1 else self.name

    def find(self, flag: str) -> Option | None:
        for o in self.options:
            if flag in o.flags:
                return o
        if flag.startswith("--") and len(flag) > 3:  # GNU: unique abbreviations work, --ext = --extract
            matches = [o for o in self.options if any(f.startswith(flag) for f in o.flags if f.startswith("--"))]
            if len(matches) == 1:
                return matches[0]
        return None


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _split_tag(line: str, desc_col: int) -> tuple[str, str]:
    """'       -4      Erzwingt IPv4' -> ('-4', 'Erzwingt IPv4'); long tags have no text on their line."""
    body = line[TAG_INDENT:]
    m = re.match(r"(\S(?:.*?\S)?) {2,}(\S.*)$", body)
    if m:  # "-4      Erzwingt …"
        return m.group(1), m.group(2)
    head = line[TAG_INDENT:desc_col].strip()
    if len(line) > desc_col and line[desc_col - 1] == " " and line[desc_col] != " " \
            and " " not in head and not head.endswith(","):
        return head, line[desc_col:].strip()  # "--help zeigt …": tag fills the gap exactly
    return body.strip(), ""


FLAG = re.compile(r"(--?[A-Za-z0-9?#@][\w?#@.+-]*)(.*)$")


def _flags(tag: str) -> tuple[list[str], bool]:
    """'-f, --file=ARCHIV' -> (['-f', '--file'], True).  '[=X]' is optional, so no argument needed."""
    flags, takes_arg = [], False
    for piece in re.split(r",\s+", tag):
        m = FLAG.match(piece.strip())
        if not m:
            continue
        flags.append(m.group(1))
        rest = m.group(2).strip()
        if rest and not rest.startswith("[="):
            takes_arg = True
    return flags, takes_arg


def parse_manpage(text: str, name: str, german: bool) -> ManPage:
    page = ManPage(name, german)
    lines = [line.rstrip() for line in text.splitlines()]
    filled = [i for i, line in enumerate(lines) if line.strip()]
    if len(filled) >= 2:  # header "TAR(1) … TAR(1)" and footer line
        lines = lines[filled[0] + 1 : filled[-1]]

    deeper: dict[int, int] = {}
    for line in lines:
        if line.strip() and _indent(line) > TAG_INDENT:
            deeper[_indent(line)] = deeper.get(_indent(line), 0) + 1
    desc_col = max(deeper, key=deeper.__getitem__) if deeper else 14

    section = group = ""
    current: Option | None = None
    para: list[str] = []
    prose: list[str] = []  # ordinary text, for pages that describe options only in sentences

    def flush() -> None:
        if current is not None and para:
            current.paragraphs.append(" ".join(para))
        para.clear()

    for line in lines:
        if not line.strip():
            flush()
            continue
        indent = _indent(line)
        if indent == 0:
            flush()
            current, section, group = None, line.strip(), ""
        elif section in NAME_SECTIONS:
            if not page.summary:
                page.summary = re.split(r"\s+[-–—]\s+", line.strip(), maxsplit=1)[-1]
        elif section in SYNOPSIS_SECTIONS:
            if not page.synopsis and indent >= TAG_INDENT:
                page.synopsis = line.strip()
        elif indent < TAG_INDENT:
            flush()
            current, group = None, line.strip()
        elif indent == TAG_INDENT:
            body = line[TAG_INDENT:]
            if body.startswith("-") and len(body) > 1 and body[1] != " ":
                tag, desc = _split_tag(line, desc_col)
                if current is not None and not current.paragraphs and not para:
                    current.tags.append(tag)  # several tag lines for one option (ssh -L)
                else:
                    flush()
                    current = Option([tag], group)
                    page.options.append(current)
                if desc:
                    para.append(desc)
            else:  # ordinary text, not an option
                flush()
                current = None
                prose.append(body.strip())
        elif current is not None:
            para.append(line.strip())
    flush()

    if not page.options:  # "Falls die Option -u angegeben ist, …" (crontab)
        for text in prose:
            for flag in re.findall(r"\b[Oo]ption(?:en)?\s+(--?[A-Za-z0-9][\w-]*)", text):
                page.options.append(Option([flag], paragraphs=[text]))

    seen: set[str] = set()
    options = []
    for o in page.options:
        flags, o.takes_arg = [], False
        for tag in o.tags:
            f, takes = _flags(tag)
            flags += f
            o.takes_arg = o.takes_arg or takes
        o.flags = [f for f in dict.fromkeys(flags) if f not in seen]
        if o.flags:
            seen.update(o.flags)
            options.append(o)
    page.options = options
    return page


@dataclass
class Used:
    """One option from the user's command line and what the man page says about it."""

    typed: str
    option: Option | None


def explain_args(page: ManPage, args: list[str], command: str = "") -> list[Used]:
    args = list(args)
    if command == "tar" and args and not args[0].startswith("-"):
        args[0] = "-" + args[0]  # old style: tar xzf archiv.tar.gz
    used: list[Used] = []
    i = 0
    while i < len(args):
        t = args[i]
        if t == "--":
            break
        if not t.startswith("-") or t == "-":
            i += 1
            continue
        option = page.find(t)
        if t.startswith("--") or option:
            name = t.split("=", 1)[0] if t.startswith("--") else t
            option = option or page.find(name)
            if option and option.takes_arg and "=" not in t and i + 1 < len(args):
                i += 1
                t += " " + args[i]
            used.append(Used(t, option))
        else:  # bundled short options: -xzf archiv
            letters = t[1:]
            for j, ch in enumerate(letters):
                option = page.find("-" + ch)
                if option and option.takes_arg:
                    value = letters[j + 1 :]
                    if not value and i + 1 < len(args):
                        i += 1
                        value = args[i]
                    used.append(Used(f"-{ch} {value}".rstrip(), option))
                    break
                used.append(Used("-" + ch, option))
        i += 1
    return used


def wants_explanation(p: Part, system: System) -> bool:
    """'? tar' and '? tar -xzf x' explain the command, '? zip entpacken' searches the tasks."""
    if not p.words or not system.is_command(p.name):
        return False
    if len(p.words) == 1 or any(a.startswith("-") and a != "-" for a in p.args):
        return True
    return p.name == "tar" and bool(re.fullmatch(r"[A-Za-z]*[cxtruA][A-Za-z]*", p.args[0]))


def page_candidates(p: Part) -> list[tuple[str, int]]:
    """Man pages to try, with how many words they cover: 'git commit -m x' -> git-commit, git."""
    w = p.words
    out = []
    if len(w) > 1 and re.fullmatch(r"[a-z][a-z0-9-]*", w[1]):
        out.append((f"{w[0]}-{w[1]}", 2))
    out.append((w[0], 1))
    return out


@dataclass
class Suggestion:
    name: str
    summary: str


def parse_apropos(text: str, words: list[str] = (), limit: int = 8) -> list[Suggestion]:
    """'cp (1)  - Dateien kopieren' lines; only commands (sections 1, 6, 8).

    With words: rank by the rarest words that match – a word found in only two
    descriptions says more than one found in a hundred – and keep the best.
    """
    found: dict[str, Suggestion] = {}
    for line in text.splitlines():
        m = re.match(r"^(\S+) \((\w+)\)\s+- (.*)$", line)
        if m and m.group(2)[0] in "168" and m.group(1) not in found:
            found[m.group(1)] = Suggestion(m.group(1), m.group(3).strip())
    items = list(found.values())
    if not words or not items:
        return items[:limit]
    patterns = [re.compile(w, re.IGNORECASE) for w in words]
    hits = {x.name: [bool(p.search(x.name + " " + x.summary)) for p in patterns] for x in items}
    counts = [sum(h[i] for h in hits.values()) for i in range(len(patterns))]
    score = {name: sum(1 / counts[i] for i, hit in enumerate(h) if hit) for name, h in hits.items()}
    best = max(score.values())
    if best == 0:
        return []
    ranked = sorted((x for x in items if score[x.name] >= best * 0.99), key=lambda x: -score[x.name])
    return ranked[:limit]


def apropos_words(query: str) -> list[str]:
    """Word stems worth looking up in the man page descriptions: 'formatieren' -> 'formati'."""
    words = []
    for w in query.lower().split():
        w = w.strip("?!.,;:\"'")
        if len(w) >= 3 and normalize(w) and not all(n in STOPWORDS for n in normalize(w)):
            words.append(re.escape(stem(w)))
    return words


# ---------------------------------------------------------------------------
# Output for explanations, and answering a "?" question
# ---------------------------------------------------------------------------


def _wrap(text: str, indent: int, width: int) -> list[str]:
    return textwrap.wrap(text, width=max(width - indent, 30), initial_indent=" " * indent,
                         subsequent_indent=" " * indent) or [""]


def _cut(text: str, room: int) -> str:
    return text if len(text) <= room else text[: max(room - 1, 10)].rstrip() + "…"


def format_manpage(s: Style, page: ManPage, used: list[Used] | None, related: list[Entry],
                   width: int, german_installed: bool) -> str:
    out = [s("1;33", f"▸ {page.title}") + (f" – {page.summary}" if page.summary else "")]
    if page.synopsis:
        out.append("    " + s("2", _cut(page.synopsis, width - 4)))
    if not page.german:
        note = "Dazu gibt es nur eine englische Handbuchseite."
        if not german_installed:
            note += " Deutsche Handbuchseiten: `sudo apt install manpages-de`"
        out.append("    " + s("33", "↳ ") + s.commands(note))

    if used is not None:  # explain the options from the command line
        out.append("")
        for u in used:
            if u.option is None:
                out.append("    " + s("36", u.typed) + "   " + s("2", "steht nicht in der Handbuchseite"))
                continue
            line = "    " + s("36", u.typed)
            others = [f for f in u.option.flags if f != u.typed.split()[0].split("=")[0]]
            if others:
                line += "   " + s("2", "auch: " + ", ".join(others))
            out.append(line)
            out += _wrap(u.option.full() or "(keine Beschreibung)", 8, width)
        out.append("")
        out.append(s("2", f"Alle Schalter: ? {page.title}   ·   ganze Handbuchseite: {man_command(page)}"))
        return "\n".join(out)

    # list every option
    if page.options:
        col = min(max(len(o.tag) for o in page.options), 30)
        group = None
        for o in page.options:
            if o.group != group:
                group = o.group
                out.append("")
                out.append("  " + s("1;35", group or "Schalter"))
            short = o.short() or "(keine Beschreibung)"
            if len(o.tag) <= col:
                out.append("    " + s("36", o.tag.ljust(col)) + "   " + _cut(short, width - col - 7))
            else:
                out.append("    " + s("36", o.tag))
                out.append("    " + " " * col + "   " + _cut(short, width - col - 7))
    else:
        out.append("")
        out.append("    Schalter konnte ich aus der Handbuchseite nicht herauslesen.")
    out.append("")
    if related:
        out.append(s("1", "Anleitungen dazu: ") + "   ".join(s("36", "? " + e.title) for e in related))
    out.append(s("2", f"Ganze Handbuchseite: {man_command(page)}   ·   "
                      f"einzelne Schalter erklären: ? {page.title} -x …   ·   ") + s("36", "Strg+Leertaste")
               + s("2", ": Schalter durchsuchen und übernehmen"))
    return "\n".join(out)


def man_command(page: ManPage) -> str:
    return f"man -L de {page.name}" if page.german else f"man {page.name}"


def answer(s: Style, query: str, tasks: list[Entry], system: System, width: int) -> tuple[str, int]:
    """Everything "?" can do: explain a command, find a task, or suggest commands via apropos."""
    query = clean_query(query)
    if not query:
        return format_search(s, "", []), 0
    parts = split_line(query)
    if query.split()[0] == "sudo":  # "? sudo -u x" explains sudo itself, not what follows
        parts = [Part(query.split())]
    if parts and wants_explanation(parts[0], system):
        p = parts[0]
        for name, covered in page_candidates(p):
            manual = system.manual(name)
            if manual is None:
                continue
            page = parse_manpage(manual[0], name, manual[1])
            args = p.words[covered:]
            used = explain_args(page, args, p.name) if args else None
            related = search(query, tasks) if used is None else []
            return format_manpage(s, page, used, related, width, system.has_german_manuals()), 0
    found, complete = search_coverage(query, tasks)
    suggestions: list[Suggestion] = []
    if not complete:  # nothing, or only part of the words found: ask the man pages too
        words = apropos_words(query)
        suggestions = parse_apropos(system.apropos(words) or "", words, limit=6) if words else []
    return format_search(s, query, found, suggestions, width), 0 if found or suggestions else 1


# ---------------------------------------------------------------------------
# Picker (Ctrl+Space): choose commands and switches for the line being typed.
#
# Everything the picker decides lives here; picker.py only draws and reads keys.
#   line empty / first word being typed  -> commands and examples from tasks.txt
#   a command is there                   -> the switches from its man page
# ---------------------------------------------------------------------------


@dataclass
class Item:
    label: str  # left column: "-z, --gzip" / "unzip datei.zip" / "tar"
    text: str  # short description
    kind: str  # "option", "command" or "example"
    detail: list[str] = field(default_factory=list)  # paragraphs shown below the list
    option: Option | None = None
    label_words: frozenset[str] = frozenset()
    text_words: frozenset[str] = frozenset()  # short text + group/title/keywords
    detail_words: frozenset[str] = frozenset()  # the long explanation


def _stems(text: str) -> frozenset[str]:
    return frozenset(stem(w) for w in normalize(text))


def _make_item(label: str, text: str, kind: str, detail: list[str], extra: str = "",
               option: Option | None = None) -> Item:
    return Item(label, text, kind, detail, option, frozenset(normalize(label)),
                _stems(text + " " + extra), _stems(" ".join(detail)))


def option_items(page: ManPage) -> list[Item]:
    return [_make_item(o.tag, o.short(), "option",
                       o.paragraphs + ([f"Gruppe: {o.group}"] if o.group else []), o.group, o)
            for o in page.options]


def command_items(tasks: list[Entry], commands: list[Suggestion]) -> list[Item]:
    """Examples from tasks.txt first (they are complete lines), then every command."""
    items = []
    for e in tasks:
        for command, explanation in e.commands:
            detail = [e.title + (f": {explanation}" if explanation else "")]
            if e.values.get("hint"):
                detail += e.values["hint"].replace("`", "").split("\n")
            items.append(_make_item(command, explanation or e.title, "example", detail,
                                    e.title + " " + e.values.get("keywords", "")))
    for c in commands:
        items.append(_make_item(c.name, c.summary, "command", [c.summary]))
    return items


def _item_score(item: Item, word: str) -> int:
    """Name before short text/group before the long explanation."""
    s = stem(word)
    if item.kind == "command" and item.label.startswith(word):
        return 12  # "unz" -> the command unzip before examples using it
    if word in item.label_words:
        return 10
    if any(w.startswith(word) for w in item.label_words):
        return 8
    if s in item.text_words:
        return 6
    if any(w.startswith(s) for w in item.text_words):
        return 5
    if s in item.detail_words:
        return 3
    if any(w.startswith(s) for w in item.detail_words):
        return 2
    if len(word) >= 5 and any(word_score(s, {w}) >= 1 for w in item.text_words):
        return 1  # typo
    return 0


def filter_items(items: list[Item], query: str) -> list[Item]:
    """Every word of the query must match somewhere; best matches first, else original order."""
    words = normalize(query)
    if not words:
        return list(items)
    scored = []
    for i, item in enumerate(items):
        scores = [_item_score(item, w) for w in words]
        if all(scores):
            scored.append((-sum(scores), i, item))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [item for _, _, item in scored]


@dataclass
class LineContext:
    mode: str  # "commands" or "options"
    word: str = ""  # commands: the half typed word before the cursor
    part: Part | None = None  # options: the command the cursor is in


def line_context(line: str, point: int) -> LineContext:
    before = line[:point]
    if not before.strip() or re.search(r"(\|\|?|&&?|;|\(|\bsudo)\s*$", before):
        return LineContext("commands")
    parts = split_line(before)
    if not parts:
        return LineContext("commands")
    last = parts[-1]
    if len(last.words) == 1 and not before[-1].isspace():
        return LineContext("commands", word=last.words[0])
    return LineContext("options", part=last)


def replace_word(line: str, point: int, word: str, new: str) -> tuple[str, int]:
    """Replace the half typed word before the cursor."""
    before = line[:point]
    if word and before.endswith(word):
        before = before[: -len(word)]
    before += new
    return before + line[point:], len(before)


def insert_at(line: str, point: int, text: str) -> tuple[str, int]:
    """Insert text at the cursor, separated by single spaces; the cursor ends up after it."""
    before, after = line[:point], line[point:].lstrip(" ")
    if before and not before[-1].isspace():
        before += " "
    before += text + " "
    return before + after, len(before)


def option_text(item: Item, value: str = "") -> str:
    """What gets inserted for an option: '-f datei.tar', '--file=x', or just '-z'."""
    flag = next((f for f in item.option.flags if not f.startswith("--")), item.option.flags[0])
    if not value:
        return flag
    if flag.startswith("--"):
        return f"{flag}={quote(value)}"
    return f"{flag} {quote(value)}"


def present_flags(page: ManPage, part: Part, covered: int) -> set[str]:
    """Flags of options already on the line (marked with ✓ in the picker)."""
    flags: set[str] = set()
    for u in explain_args(page, part.words[covered:], part.name):
        if u.option:
            flags.update(u.option.flags)
    return flags
