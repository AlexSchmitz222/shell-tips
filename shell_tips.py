#!/usr/bin/env python3
"""shell-tips – hints for bash beginners, fully offline.

    shell-tips search zip entpacken        look something up (short form: ? zip entpacken)
    shell-tips check --status 1 -- "cmd"   hint for a failed command (called by shell-tips.bash)
    shell-tips help                        show help

All knowledge lives in data/tasks.txt and data/errors.txt. Own entries in the
same format go to ~/.config/shell-tips/ and are loaded in addition.

User-facing output is German on purpose; code and names are English.
"""

from __future__ import annotations

import difflib
import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROGRAM_DIR = Path(__file__).resolve().parent
DATA_DIRS = [
    PROGRAM_DIR / "data",
    Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shell-tips",
]

# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def highlight_commands(text: str) -> str:
    """Text in `backticks` is shown in color (without the backticks)."""
    return re.sub(r"`([^`]+)`", lambda m: _c("36", m.group(1)), text)


def show_hint(text: str) -> None:
    lines = text.strip().split("\n")
    print(_c("1;33", "💡 Tipp:"), highlight_commands(lines[0]))
    for line in lines[1:]:
        print("         " + highlight_commands(line))


# ---------------------------------------------------------------------------
# Data files
#
#   # comment
#   [Title]
#   key = value
#   some command          # with explanation
# ---------------------------------------------------------------------------


@dataclass
class Entry:
    title: str
    values: dict[str, str] = field(default_factory=dict)
    commands: list[tuple[str, str]] = field(default_factory=list)


KEY_LINE = re.compile(r"^(keywords|hint|command|status)\s*=\s*(.*)$")


def read_data_file(path: Path) -> list[Entry]:
    entries: list[Entry] = []
    current: Entry | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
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


def load(name: str) -> list[Entry]:
    entries: list[Entry] = []
    for d in DATA_DIRS:
        path = d / name
        if path.is_file():
            try:
                entries += read_data_file(path)
            except (OSError, UnicodeDecodeError) as e:
                print(f"shell-tips: konnte {path} nicht lesen: {e}", file=sys.stderr)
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
        return []

    scored = []
    for e, stems in index:
        scores = [word_score(w, stems) for w in words]
        hits = sum(1 for s in scores if s > 0)
        if hits:
            scored.append((hits, sum(scores), e))

    if not scored:
        return []
    scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
    best_hits, best_score, _ = scored[0]
    return [e for hits, score, e in scored if hits == best_hits and score >= best_score * 0.75][:3]


def show_entry(e: Entry) -> None:
    print(_c("1", "▸ " + e.title))
    width = min(max((len(c) for c, _ in e.commands), default=0), 44)
    for command, explanation in e.commands:
        if explanation:
            print("    " + _c("36", command.ljust(width)) + "   " + _c("2", explanation))
        else:
            print("    " + _c("36", command))
    hint = e.values.get("hint")
    if hint:
        for line in hint.split("\n"):
            print("    " + _c("33", "↳ ") + highlight_commands(line))


def cmd_search(args: list[str]) -> int:
    query = " ".join(args).strip()
    if not query:
        print("Frag einfach drauflos, z. B.:  ? zip entpacken   ? speicherplatz   ? programm installieren")
        return 0
    found = search(query, load("tasks.txt"))
    if not found:
        print(f"Zu „{query}“ kenne ich noch nichts. Versuch andere Wörter, oder:")
        print("    " + _c("36", "apropos stichwort") + "   " + _c("2", "durchsucht die (englischen) Handbuchseiten"))
        print("    " + _c("36", "shell-tips help") + "     " + _c("2", "eigene Einträge hinzufügen"))
        return 1
    for i, e in enumerate(found):
        if i:
            print()
        show_entry(e)
    return 0


# ---------------------------------------------------------------------------
# Splitting a command line
# ---------------------------------------------------------------------------

OPERATORS = {"&&", "||", ";", "|", "&", "|&", ";;", "(", ")"}
REDIRECTS = {">", ">>", "<", ">|", "&>", "&>>", ">&", "<<", "<<<"}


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
        return " ".join(shlex.quote(w) for w in self.words)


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
# Filesystem helpers
# ---------------------------------------------------------------------------


def as_path(arg: str) -> Path:
    return Path(os.path.expanduser(arg))


def has_wildcards(arg: str) -> bool:
    return any(c in arg for c in "*?[]$`")


def similar_names(arg: str, dirs_only: bool = False) -> list[str]:
    """Find names similar to a non-existing path in the same directory."""
    p = as_path(arg.rstrip("/") or arg)
    try:
        names = [n.name for n in p.parent.iterdir() if not dirs_only or n.is_dir()]
    except OSError:
        return []
    lower = {n.lower(): n for n in names}
    matches = difflib.get_close_matches(p.name.lower(), list(lower), n=3, cutoff=0.7)
    prefix = arg.rstrip("/")[: -len(p.name)] if p.name else ""
    return [prefix + lower[m] for m in matches]


def can_write(p: Path) -> bool:
    """May the current user create or modify p?"""
    if p.exists():
        return os.access(p, os.W_OK)
    parent = p.parent
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    return os.access(parent, os.W_OK)


def is_root() -> bool:
    return os.geteuid() == 0


def quote(arg: str) -> str:
    return shlex.quote(arg)


# ---------------------------------------------------------------------------
# Smart checks after a failure.
#
# Each function gets one part of the command line and the exit status and
# returns a hint – or None if it has nothing useful to say.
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


def check_apt_without_sudo(p: Part, status: int) -> str | None:
    if p.name in ("apt", "apt-get") and not p.sudo and not is_root():
        if p.operands and p.operands[0] in APT_SUBCOMMANDS:
            return (
                f"Programme installieren/entfernen braucht Admin-Rechte:\n"
                f"`sudo {p.text()}`   (oder kurz: `sudo !!` = letzten Befehl mit sudo wiederholen)"
            )
    return None


def check_unknown_package(p: Part, status: int) -> str | None:
    if p.name not in ("apt", "apt-get") or not (p.sudo or is_root()):
        return None
    if not p.operands or p.operands[0] != "install" or not shutil.which("apt-cache"):
        return None
    packages = [x for x in p.operands[1:] if "/" not in x and not x.endswith(".deb")]
    for package in packages:
        try:
            out = subprocess.run(
                ["apt-cache", "policy", package], capture_output=True, text=True, timeout=5
            ).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None
        if "Candidate:" in out and "Candidate: (none)" not in out:
            continue
        # unknown package -> look for similar names
        suggestions: list[str] = []
        try:
            names = subprocess.run(
                ["apt-cache", "pkgnames", package[:2]], capture_output=True, text=True, timeout=5
            ).stdout.split()
            suggestions = difflib.get_close_matches(package, names, n=3, cutoff=0.75)
        except (OSError, subprocess.TimeoutExpired):
            pass
        text = f"Ein Paket namens „{package}“ kenne ich nicht."
        if suggestions:
            text += " Meintest du: " + ", ".join(f"`{s}`" for s in suggestions) + "?"
        text += f"\nSuchen: `apt search {package}`   ·   Paketliste auffrischen: `sudo apt update`"
        return text
    return None


def check_sudo_redirect(p: Part, status: int) -> str | None:
    if not p.sudo or is_root():
        return None
    for op, target in p.redirects:
        if op in (">", ">>", ">|") and target and not can_write(as_path(target)):
            tee = "sudo tee -a" if op == ">>" else "sudo tee"
            return (
                f"`sudo` gilt nicht für `{op}` – das Schreiben in die Datei macht deine Shell ohne Admin-Rechte.\n"
                f"So geht's: `{p.text()} | {tee} {quote(target)}`"
            )
    return None


def check_system_path(p: Part, status: int) -> str | None:
    if p.sudo or is_root():
        return None
    for op, target in p.redirects:
        if op in (">", ">>", ">|") and target and not can_write(as_path(target)):
            tee = "sudo tee -a" if op == ">>" else "sudo tee"
            return (
                f"In „{target}“ darf nur der Admin schreiben. `sudo` vor dem Befehl hilft bei `{op}` nicht, aber das hier:\n"
                f"`{p.text()} | {tee} {quote(target)}`"
            )
    if p.name not in WRITE_COMMANDS:
        return None
    for arg in p.operands:
        path = as_path(arg)
        if path.is_absolute() and not has_wildcards(arg) and not can_write(path):
            return f"Dort darf nur der Admin etwas ändern. Mit Admin-Rechten: `sudo {p.text()}`"
    return None


def check_cd(p: Part, status: int) -> str | None:
    if p.name != "cd":
        return None
    targets = p.operands
    if len(targets) > 1:
        joined = " ".join(targets)
        if as_path(joined).is_dir():
            return (
                f"Der Name enthält Leerzeichen. Setz ihn in Anführungszeichen: `cd {quote(joined)}`\n"
                f"Noch einfacher: die ersten Buchstaben tippen und Tab drücken – bash ergänzt den Rest."
            )
        return None
    if not targets or has_wildcards(targets[0]):
        return None
    target = targets[0]
    path = as_path(target)
    if path.is_file():
        return (
            f"„{target}“ ist eine Datei, kein Ordner.\n"
            f"Anzeigen: `less {quote(target)}`   ·   mit passendem Programm öffnen: `xdg-open {quote(target)}`"
        )
    if path.is_dir():
        if not os.access(path, os.X_OK):
            return f"In „{target}“ darfst du nicht hinein. Inhalt mit Admin-Rechten anzeigen: `sudo ls {quote(target)}`"
        return None
    similar = similar_names(target, dirs_only=True)
    if similar:
        return f"Den Ordner „{target}“ gibt es nicht. Meintest du `cd {quote(similar[0])}`?"
    return f"Den Ordner „{target}“ gibt es nicht. Mit `ls` siehst du, was hier liegt (Tab ergänzt Namen automatisch)."


def check_rm_directory(p: Part, status: int) -> str | None:
    if p.name == "rm" and not p.has_option("-r", "-R", "--recursive"):
        for arg in p.operands:
            if as_path(arg).is_dir():
                return (
                    f"„{arg}“ ist ein Ordner. In den Papierkorb: `gio trash {quote(arg)}`\n"
                    f"Endgültig samt Inhalt löschen: `rm -r {quote(arg)}` (Vorsicht, kein Papierkorb!)"
                )
    if p.name == "rmdir":
        for arg in p.operands:
            path = as_path(arg)
            if path.is_dir() and any(path.iterdir()):
                return (
                    f"`rmdir` löscht nur leere Ordner, und „{arg}“ ist nicht leer.\n"
                    f"In den Papierkorb: `gio trash {quote(arg)}`   ·   endgültig: `rm -r {quote(arg)}`"
                )
    return None


def check_cp_directory(p: Part, status: int) -> str | None:
    if p.name != "cp" or p.has_option("-r", "-R", "-a", "--recursive", "--archive"):
        return None
    for arg in p.operands[:-1]:
        if as_path(arg).is_dir():
            return f"„{arg}“ ist ein Ordner. Ordner kopierst du mit `-r`: `cp -r {' '.join(quote(a) for a in p.args)}`"
    return None


def check_mkdir_parents(p: Part, status: int) -> str | None:
    if p.name != "mkdir" or p.has_option("-p", "--parents"):
        return None
    for arg in p.operands:
        if not as_path(arg.rstrip("/")).parent.exists():
            return f"Der Ordner darüber existiert noch nicht. Mit `-p` legt mkdir alle Zwischenordner an: `mkdir -p {quote(arg)}`"
    return None


def check_run_script(p: Part, status: int) -> str | None:
    name = p.name
    if status == 126 and "/" in name:
        path = as_path(name)
        if path.is_dir():
            return f"„{name}“ ist ein Ordner. Hinein wechseln: `cd {quote(name)}`"
        if path.is_file() and not os.access(path, os.X_OK):
            return (
                f"„{name}“ darf noch nicht ausgeführt werden. Einmalig erlauben: `chmod +x {quote(name)}`\n"
                f"Danach klappt `{quote(name)}`. (Alternativ ohne chmod: `bash {quote(name)}`)"
            )
    if status == 127 and "/" not in name and Path(name).is_file():
        text = f"Programme aus dem aktuellen Ordner startest du mit `./` davor: `./{name}`"
        if not os.access(name, os.X_OK):
            text += f"\nVorher einmal ausführbar machen: `chmod +x {quote(name)}`"
        return text
    return None


def check_suspended(p: Part, status: int) -> str | None:
    if status == 148:  # 128 + SIGTSTP (Ctrl+Z)
        return (
            "Strg+Z hält ein Programm nur an, es läuft noch im Hintergrund.\n"
            "Zurückholen: `fg`   ·   alle angehaltenen anzeigen: `jobs`   ·   wirklich beenden: Strg+C"
        )
    return None


def check_git_repo(p: Part, status: int) -> str | None:
    if p.name != "git" or not p.operands:
        return None
    if p.operands[0] in ("init", "clone", "config", "help", "version") or p.has_option("-C"):
        return None
    cwd = Path.cwd()
    for d in (cwd, *cwd.parents):
        if (d / ".git").exists():
            return None
    return (
        "Hier ist kein Git-Repository. Wechsle in deinen Projektordner (`cd projekt`)\n"
        "oder leg hier ein neues an: `git init`"
    )


def check_pip(p: Part, status: int) -> str | None:
    is_pip = p.name in ("pip", "pip3") or (p.name.startswith("python") and p.args[:2] == ["-m", "pip"])
    if not is_pip or "install" not in p.operands or os.environ.get("VIRTUAL_ENV"):
        return None
    return (
        "Ubuntu schützt sein eigenes Python vor pip. Je nachdem, was du vorhast:\n"
        "Programm (z. B. ein Werkzeug): `pipx install name`  (pipx gibt's mit `sudo apt install pipx`)\n"
        "Bibliothek fürs System: `sudo apt install python3-name`\n"
        "Eigenes Projekt: `python3 -m venv .venv && source .venv/bin/activate`, danach geht `pip install`"
    )


def check_file_typo(p: Part, status: int) -> str | None:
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
        if has_wildcards(arg) or as_path(arg).exists():
            continue
        similar = similar_names(arg)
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


def simple_rules(p: Part, status: int, rules: list[Entry]) -> list[str]:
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
            print(f"shell-tips: ungültiges Muster in Regel [{r.title}]: {pattern}", file=sys.stderr)
    return hints


def find_hints(line: str, status: int) -> list[str]:
    parts = split_line(line)
    if not parts:
        return []
    rules = load("errors.txt")
    hints: list[str] = []
    # The last part of a line is usually the one that failed.
    for p in reversed(parts):
        for check in SMART_CHECKS:
            try:
                hint = check(p, status)
            except OSError:
                hint = None
            if hint:
                hints.append(hint)
        hints += simple_rules(p, status, rules)
        if hints:
            break
    return list(dict.fromkeys(hints))[:2]


def cmd_check(args: list[str]) -> int:
    status = 1
    if len(args) >= 2 and args[0] == "--status":
        try:
            status = int(args[1])
        except ValueError:
            pass
        args = args[2:]
    if args[:1] == ["--"]:
        args = args[1:]
    for hint in find_hints(" ".join(args), status):
        show_hint(hint)
    return 0


# ---------------------------------------------------------------------------


def cmd_help() -> int:
    own = DATA_DIRS[1]
    print(
        f"""{_c("1", "shell-tips")} – kleine Hinweise für die bash, komplett offline

  {_c("36", "? zip entpacken")}       nachschlagen, wie etwas geht
  {_c("36", "shell-tips off")} / {_c("36", "shell-tips on")}     Hinweise nach Fehlern ab-/anschalten (für dieses Fenster)
  {_c("36", "shell-tips help")}       diese Hilfe

Nach einem fehlgeschlagenen Befehl meldet sich shell-tips von selbst, wenn es etwas weiß.

{_c("1", "Eigene Einträge")}
  Leg Dateien im selben Format wie in {PROGRAM_DIR / "data"} an:
    {own / "tasks.txt"}    (für ?)
    {own / "errors.txt"}   (für Hinweise nach Fehlern)

  Beispiel für tasks.txt:
    [Bilder verkleinern]
    keywords = bild foto verkleinern groesse resize
    convert bild.jpg -resize 50% klein.jpg   # braucht: sudo apt install imagemagick"""
    )
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("help", "-h", "--help"):
        return cmd_help()
    command, rest = argv[0], argv[1:]
    if rest[:1] == ["--"]:
        rest = rest[1:]
    if command == "search":
        return cmd_search(rest)
    if command == "check":
        return cmd_check(rest)
    return cmd_search(argv)  # "shell-tips zip entpacken" works like "? zip entpacken"


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
