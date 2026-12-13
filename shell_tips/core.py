# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Pure logic of shell-tips.

Nothing in here touches the system: no os, sys, subprocess or file access.
Everything platform-specific comes in through the System protocol; system.py
implements it for the local machine, tests use a fake.

Every text for the user is English source text in _(). The adapter loads the
gettext catalog of the chosen language (po/<lang>.po) and hands it in with
set_translation(); which language that is, is decided here (choose_language).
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
# Languages and translation
# ---------------------------------------------------------------------------

LANGUAGES = ("en", "de")  # "en" is the source language; the others have po/<lang>.po
LANGUAGE_SETTINGS = ("system", *LANGUAGES)

_translate: Callable[[str], str] = str


def set_translation(translate: Callable[[str], str]) -> None:
    """Install the translation for all texts (str = English, the source language)."""
    global _translate
    _translate = translate


def _(text: str) -> str:
    return _translate(text)


def language_from_env(values: list[str | None]) -> str | None:
    """Like gettext: the first non-empty one of LANGUAGE, LC_ALL, LC_MESSAGES, LANG decides.

    "C"/"POSIX" there means English (and LANGUAGE is then ignored, as in GNU gettext). Its
    colon-separated list (only LANGUAGE has one) gives the first supported language.
    """
    language = values[0] if values else None
    # the locale that applies without LANGUAGE: LC_ALL, LC_MESSAGES, LANG (first non-empty)
    effective = next((v for v in values[1:] if v), "")
    if effective.split(".")[0] in ("C", "POSIX"):
        return None
    for part in (language or effective).split(":"):
        code = part.split(".")[0].split("_")[0].split("@")[0].lower()
        if code in LANGUAGES:
            return code
    return None
    locale_value = next((v for v in non_empty[1:] if v), "") if values and values[0] else non_empty[0]
    # the locale that applies without LANGUAGE: LC_ALL, LC_MESSAGES, LANG (first non-empty)
    effective = next((v for v in values[1:] if v), "")
    if effective.split(".")[0] in ("C", "POSIX"):
        return None
    for part in non_empty[0].split(":"):
        code = part.split(".")[0].split("_")[0].split("@")[0].lower()
        if code in LANGUAGES:
            return code
    return None


def choose_language(setting: str, env_values: list[str | None]) -> str:
    """'de'/'en' as set by `shell-tips language`, else the system language, else English."""
    if setting in LANGUAGES:
        return setting
    return language_from_env(env_values) or "en"


def other_language(lang: str) -> str:
    return "de" if lang == "en" else "en"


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
    extra: str = ""  # title and keywords of the same entry in the other language

    @property
    def search_text(self) -> str:
        return " ".join([self.title, self.values.get("keywords", ""), self.extra])


KEY_LINE = re.compile(r"^(id|keywords|hint|command|status)\s*=\s*(.*)$")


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
        command, _sep, explanation = line.strip().partition(" # ")
        current.commands.append((command.strip(), explanation.strip()))
    return entries


def merge_languages(primary: list[Entry], secondary: list[Entry]) -> list[Entry]:
    """Entries of the chosen language, searchable with the words of the other one too.

    Entries are linked by their id. An entry that only exists in the other
    language is kept, so nothing gets lost.
    """
    other = {e.values["id"]: e for e in secondary if "id" in e.values}
    merged, seen = [], set()
    for e in primary:
        o = other.get(e.values.get("id", ""))
        if o is not None:
            e.extra = o.title + " " + o.values.get("keywords", "")
            o.extra = e.title + " " + e.values.get("keywords", "")
            seen.add(e.values["id"])
        merged.append(e)
    merged += [o for key, o in other.items() if key not in seen]
    return merged


# ---------------------------------------------------------------------------
# Search:  ? zip entpacken  /  ? extract zip
# ---------------------------------------------------------------------------

STOPWORDS = set(
    # German
    """wie ich kann man mache macht machen eine einen einem einer ein der die das den dem des
    mit von vom zu zum zur in im auf an und oder mein meine meinen meinem meiner alle alles ist
    sind was wo welche welcher welches bitte will moechte moechten soll sollte ganz mal so es sich
    mir mich dir nach fuer bei geht gehts bekomme kriege lassen wird werden auch noch nur"""
    # English
    """ the a an how to do does i of in on is are my can could what which where with for from
    and or it its this that these please want need get make me you your into by at be should
    would there some any""".split()
)

# German and English suffixes, longest first
SUFFIXES = ("ungen", "ung", "ing", "ern", "en", "er", "ed", "es", "em", "e", "n", "s", "t")


def normalize(text: str) -> list[str]:
    text = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.findall(r"[a-z0-9]+", text)


def stem(word: str) -> str:
    """Very rough stemming: 'entpacke', 'entpacken', 'entpackt' -> 'entpack'; 'extracting' -> 'extract'."""
    for _round in range(2):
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
        index.append((e, {stem(w) for w in normalize(e.search_text)}))
    known = set().union(*(s for _entry, s in index)) if index else set()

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
    best_hits, best_score, _best = scored[0]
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

    def manual(self, name: str, lang: str) -> tuple[str, str] | None:
        """The man page as plain text, in lang if there is one: (text, language of the page).
        None if there is no page at all."""

    def has_manuals(self, lang: str) -> bool:
        """Are man pages in this language installed (German on Debian/Ubuntu: manpages-de)?"""

    def apropos(self, words: list[str], lang: str) -> str | None:
        """Output of `apropos` for pages matching any of the words, descriptions in lang if possible."""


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
        # names with control characters would reach the terminal as escape sequences
        names = [n for n in system.list_dir(folder)
                 if n.isprintable() and (not dirs_only or system.is_dir(str(p.parent / n)))]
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
            return _(
                "Installing/removing programs needs admin rights:\n"
                "`sudo {command}`   (or short: `sudo !!` = repeat the last command with sudo)"
            ).format(command=p.text())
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
        text = _("I don't know a package called “{package}”.").format(package=package)
        if suggestions:
            text += " " + _("Did you mean: {names}?").format(names=", ".join(f"`{s}`" for s in suggestions))
        text += "\n" + _("Search: `apt search {package}`   ·   refresh the package list: `sudo apt update`").format(
            package=package)
        return text
    return None


def check_sudo_redirect(p: Part, status: int, system: System) -> str | None:
    if not p.sudo or system.is_root():
        return None
    blocked = blocked_redirect(system, p)
    if blocked:
        op, target = blocked
        return _(
            "`sudo` does not apply to `{op}` – your shell writes the file, without admin rights.\n"
            "This works: {fix}"
        ).format(op=op, fix=tee_fix(p, op, target))
    return None


def check_system_path(p: Part, status: int, system: System) -> str | None:
    if p.sudo or system.is_root():
        return None
    blocked = blocked_redirect(system, p)
    if blocked:
        op, target = blocked
        return _(
            "Only the admin may write to “{target}”. `sudo` in front of the command does not help with `{op}`, "
            "but this does:\n{fix}"
        ).format(target=target, op=op, fix=tee_fix(p, op, target))
    if p.name not in WRITE_COMMANDS:
        return None
    for arg in p.operands:
        path = system.expand(arg)
        if path.startswith("/") and not has_wildcards(arg) and not can_write(system, path):
            return _("Only the admin may change things there. With admin rights: `sudo {command}`").format(
                command=p.text())
    return None


def check_cd(p: Part, status: int, system: System) -> str | None:
    if p.name != "cd":
        return None
    targets = p.operands
    if len(targets) > 1:
        joined = " ".join(targets)
        if system.is_dir(system.expand(joined)):
            return _(
                "The name contains spaces. Put it in quotes: `cd {name}`\n"
                "Even easier: type the first letters and press Tab – bash completes the rest."
            ).format(name=quote(joined))
        return None
    if not targets or has_wildcards(targets[0]):
        return None
    target = targets[0]
    path = system.expand(target)
    if system.is_file(path):
        return _(
            "“{target}” is a file, not a folder.\n"
            "Show it: `less {name}`   ·   open it with the matching program: `xdg-open {name}`"
        ).format(target=target, name=quote(target))
    if system.is_dir(path):
        if not system.executable(path):
            return _("You may not enter “{target}”. Show its contents with admin rights: `sudo ls {name}`").format(
                target=target, name=quote(target))
        return None
    similar = similar_names(system, target, dirs_only=True)
    if similar:
        return _("There is no folder “{target}”. Did you mean `cd {name}`?").format(
            target=target, name=quote(similar[0]))
    return _("There is no folder “{target}”. `ls` shows what is here (Tab completes names automatically).").format(
        target=target)


def check_rm_directory(p: Part, status: int, system: System) -> str | None:
    if p.name == "rm" and not p.has_option("-r", "-R", "--recursive"):
        for arg in p.operands:
            if system.is_dir(system.expand(arg)):
                return _(
                    "“{arg}” is a folder. To the trash: `gio trash {name}`\n"
                    "Delete it with everything in it, for good: `rm -r {name}` (careful, no trash!)"
                ).format(arg=arg, name=quote(arg))
    if p.name == "rmdir":
        for arg in p.operands:
            path = system.expand(arg)
            if system.is_dir(path) and system.list_dir(path):
                return _(
                    "`rmdir` only deletes empty folders, and “{arg}” is not empty.\n"
                    "To the trash: `gio trash {name}`   ·   for good: `rm -r {name}`"
                ).format(arg=arg, name=quote(arg))
    return None


def check_cp_directory(p: Part, status: int, system: System) -> str | None:
    if p.name != "cp" or p.has_option("-r", "-R", "-a", "--recursive", "--archive"):
        return None
    for arg in p.operands[:-1]:
        if system.is_dir(system.expand(arg)):
            return _("“{arg}” is a folder. Folders are copied with `-r`: `cp -r {args}`").format(
                arg=arg, args=" ".join(quote(a) for a in p.args))
    return None


def check_mkdir_parents(p: Part, status: int, system: System) -> str | None:
    if p.name != "mkdir" or p.has_option("-p", "--parents"):
        return None
    for arg in p.operands:
        if not system.exists(parent(system.expand(arg.rstrip("/")))):
            return _("The folder above does not exist yet. With `-p`, mkdir creates all folders in between: "
                     "`mkdir -p {name}`").format(name=quote(arg))
    return None


def check_run_script(p: Part, status: int, system: System) -> str | None:
    name = p.name
    if status == 126 and "/" in name:
        path = system.expand(name)
        if system.is_dir(path):
            return _("“{name}” is a folder. Go into it: `cd {quoted}`").format(name=name, quoted=quote(name))
        if system.is_file(path) and not system.executable(path):
            return _(
                "“{name}” may not be run yet. Allow it once: `chmod +x {quoted}`\n"
                "Then `{quoted}` works. (Or without chmod: `bash {quoted}`)"
            ).format(name=name, quoted=quote(name))
    if status == 127 and "/" not in name and system.is_file(name):
        text = _("Programs in the current folder are started with `./` in front: `./{name}`").format(name=name)
        if not system.executable(name):
            text += "\n" + _("Make it executable once first: `chmod +x {name}`").format(name=quote(name))
        return text
    return None


def check_suspended(p: Part, status: int, system: System) -> str | None:
    if status == 148:  # 128 + SIGTSTP (Ctrl+Z)
        return _(
            "Ctrl+Z only pauses a program, it is still there in the background.\n"
            "Bring it back: `fg`   ·   show all paused ones: `jobs`   ·   really quit: Ctrl+C"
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
    return _(
        "This is not a Git repository. Change to your project folder (`cd project`)\n"
        "or create a new one here: `git init`"
    )


def check_pip(p: Part, status: int, system: System) -> str | None:
    is_pip = p.name in ("pip", "pip3") or (p.name.startswith("python") and p.args[:2] == ["-m", "pip"])
    if not is_pip or "install" not in p.operands or system.env("VIRTUAL_ENV"):
        return None
    return _(
        "Ubuntu protects its own Python from pip. Depending on what you want:\n"
        "A program (e.g. a tool): `pipx install name`  (get pipx with `sudo apt install pipx`)\n"
        "A library for the system: `sudo apt install python3-name`\n"
        "Your own project: `python3 -m venv .venv && source .venv/bin/activate`, then `pip install` works"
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
            return _("“{arg}” does not exist. Did you mean “{similar}”?  (Tip: Tab completes names automatically)").format(
                arg=arg, similar=similar[0])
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
            warn(_("shell-tips: invalid pattern in rule [{title}]: {pattern}").format(title=r.title, pattern=pattern))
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
    label = _("💡 Tip:")
    out = [s("1;33", label) + " " + s.commands(lines[0])]
    out += [" " * (len(label) + 2) + s.commands(line) for line in lines[1:]]  # the emoji is two columns wide
    return "\n".join(out)


def format_entry(s: Style, e: Entry) -> str:
    out = [s("1", "▸ " + e.title)]
    width = min(max((len(c) for c, _expl in e.commands), default=0), 44)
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
            _("Just ask, e.g.:") + "  " + s("36", _("? extract zip")) + "   "
            + s("36", _("? disk space")) + "   " + s("36", _("? install program")),
            _("What else shell-tips can do:") + " " + s("36", "shell-tips help"),
        ])
    if suggestions:
        col = max(len(x.name) for x in suggestions)
        lines = ["    " + s("36", x.name.ljust(col)) + "   " + _cut(x.summary, width - col - 7) for x in suggestions]
        lines.append(s("2", _("More about one of them, e.g.: ? {name}").format(name=suggestions[0].name)))
        if not found:
            return "\n".join([_("I have no ready-made answer for “{query}”. According to the man pages, "
                                "these might fit:").format(query=query)] + lines)
        return "\n\n".join(format_entry(s, e) for e in found) + "\n\n" + "\n".join(
            [s("1", _("According to the man pages, these might fit too:"))] + lines)
    if not found:
        keyword = _("keyword")
        return "\n".join([
            _("I don't know anything about “{query}” yet. Try other words, or:").format(query=query),
            "    " + s("36", f"apropos {keyword}") + "   " + s("2", _("searches the man pages")),
            "    " + s("36", "shell-tips help") + "   " + s("2", _("help for shell-tips and own entries")),
        ])
    return "\n\n".join(format_entry(s, e) for e in found)


def format_help(s: Style, program_dir: str, own_dir: str, version: str, language: str, setting: str) -> str:
    def row(command: str, text: str) -> str:
        return "  " + s("36", command.ljust(34)) + text

    def title(text: str) -> str:
        return "\n" + s("1", text)

    names = {"en": _("English"), "de": _("German"), "system": _("system language")}
    return "\n".join([
        f"{s('1', 'shell-tips')} {version} – " + _("small hints for bash, completely offline"),
        title(_("Looking things up")),
        row(_("? keywords"), _("look up how to do something, e.g. ? extract zip")),
        row(_("? command"), _("explain a command with all its switches, e.g. ? tar")),
        row(_("? command -switch …"), _("explain only the switches used, e.g. ? tar -xzf a.tar.gz")),
        row(_("Ctrl+Space"), _("while typing: search matching commands or switches and take them")),
        row("", _("over into the line (nothing is run; Esc done, Ctrl+C cancel)")),
        row(_("shell-tips keywords"), _("the same as ?")),
        row(_("shell-tips search keywords"), _("the same (spelled out)")),
        "  " + _("Explanations come from the man pages, in your language if installed (German: manpages-de)."),
        "  " + _("If there is no ready-made answer, ? suggests matching commands from the man pages."),
        title(_("Hints after errors")),
        "  " + _("After a failed command, shell-tips speaks up by itself if it knows something."),
        row("shell-tips off", _("switch hints off (this window only)")),
        row("shell-tips on", _("switch them on again")),
        row(_('shell-tips check --status N -- "command"'), ""),
        row("", _("get the hint for a command with exit code N")),
        row("", _("(shell-tips does this by itself, handy for trying things out)")),
        title(_("Settings")),
        row("shell-tips language de|en|system", _("language (now: {name})").format(
            name=names.get(setting, setting) + ("" if setting != "system" else f" = {names[language]}"))),
        row("shell-tips greeting off", _("no note when a terminal opens (permanently)")),
        row("shell-tips greeting on", _("show the note again")),
        row("NO_COLOR=1", _("environment variable: output without colors")),
        title(_("Help")),
        row("shell-tips help", _("this help (also: shell-tips, -h, --help)")),
        title(_("Own entries")),
        "  " + _("Create files in the same format as in {folder}:").format(folder=f"{program_dir}/data/{language}"),
        f"    {own_dir}/tasks.txt    " + _("(for ?)"),
        f"    {own_dir}/errors.txt   " + _("(for hints after errors)"),
        "",
        "  " + _("Example for tasks.txt:"),
        "    " + _("[Shrink pictures]"),
        "    keywords = " + _("picture photo shrink size resize"),
        "    convert " + _("picture.jpg -resize 50% small.jpg   # needs: sudo apt install imagemagick"),
        title(_("Removing")),
        row(quote(program_dir + "/install.sh") + " --uninstall", ""),
        row("", _("takes shell-tips out of ~/.bashrc and deletes the program")),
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
    lang: str = "en"  # language of the page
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


def parse_manpage(text: str, name: str, lang: str) -> ManPage:
    page = ManPage(name, lang)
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


def language_note(page_lang: str, lang: str, installed: bool) -> str:
    """Said when the man page is not in the chosen language."""
    if page_lang == lang:
        return ""
    if page_lang == "en":
        note = _("There is only an English man page for this.")
    else:
        note = _("There is only a German man page for this.")
    if lang == "de" and not installed:
        note += " " + _("German man pages: `sudo apt install manpages-de`")
    return note


def format_manpage(s: Style, page: ManPage, used: list[Used] | None, related: list[Entry],
                   width: int, lang: str, installed: bool) -> str:
    out = [s("1;33", f"▸ {page.title}") + (f" – {page.summary}" if page.summary else "")]
    if page.synopsis:
        out.append("    " + s("2", _cut(page.synopsis, width - 4)))
    note = language_note(page.lang, lang, installed)
    if note:
        out.append("    " + s("33", "↳ ") + s.commands(note))
    no_description = _("(no description)")

    if used is not None:  # explain the options from the command line
        out.append("")
        for u in used:
            if u.option is None:
                out.append("    " + s("36", u.typed) + "   " + s("2", _("not in the man page")))
                continue
            line = "    " + s("36", u.typed)
            others = [f for f in u.option.flags if f != u.typed.split()[0].split("=")[0]]
            if others:
                line += "   " + s("2", _("also: {flags}").format(flags=", ".join(others)))
            out.append(line)
            out += _wrap(u.option.full() or no_description, 8, width)
        out.append("")
        out.append(s("2", _("All switches: ? {command}   ·   whole man page: {man}").format(
            command=page.title, man=man_command(page))))
        return "\n".join(out)

    # list every option
    if page.options:
        col = min(max(len(o.tag) for o in page.options), 30)
        group = None
        for o in page.options:
            if o.group != group:
                group = o.group
                out.append("")
                out.append("  " + s("1;35", group or _("Switches")))
            short = o.short() or no_description
            if len(o.tag) <= col:
                out.append("    " + s("36", o.tag.ljust(col)) + "   " + _cut(short, width - col - 7))
            else:
                out.append("    " + s("36", o.tag))
                out.append("    " + " " * col + "   " + _cut(short, width - col - 7))
    else:
        out.append("")
        out.append("    " + _("I could not read any switches from the man page."))
    out.append("")
    if related:
        out.append(s("1", _("Related answers:") + " ") + "   ".join(s("36", "? " + e.title) for e in related))
    out.append(s("2", _("Whole man page: {man}   ·   explain single switches: ? {command} -x …   ·   ").format(
        man=man_command(page), command=page.title)) + s("36", _("Ctrl+Space"))
               + s("2", ": " + _("search switches and take them over")))
    return "\n".join(out)


def man_command(page: ManPage) -> str:
    return f"man -L {page.lang} {page.name}"


def find_manual(system: System, name: str, lang: str) -> ManPage | None:
    """The man page in the chosen language, else in the other one."""
    for wanted in (lang, other_language(lang)):
        manual = system.manual(name, wanted)
        if manual is not None:
            return parse_manpage(manual[0], name, manual[1])
    return None


def answer(s: Style, query: str, tasks: list[Entry], system: System, width: int, lang: str) -> tuple[str, int]:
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
            page = find_manual(system, name, lang)
            if page is None:
                continue
            args = p.words[covered:]
            used = explain_args(page, args, p.name) if args else None
            related = search(query, tasks) if used is None else []
            return format_manpage(s, page, used, related, width, lang, system.has_manuals(lang)), 0
    found, complete = search_coverage(query, tasks)
    suggestions: list[Suggestion] = []
    if not complete:  # nothing, or only part of the words found: ask the man pages too
        words = apropos_words(query)
        for wanted in (lang, other_language(lang)) if words else ():
            suggestions = parse_apropos(system.apropos(words, wanted) or "", words, limit=6)
            if suggestions:
                break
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
                       o.paragraphs + ([_("Group: {group}").format(group=o.group)] if o.group else []), o.group, o)
            for o in page.options]


def command_items(tasks: list[Entry], commands: list[Suggestion]) -> list[Item]:
    """Examples from tasks.txt first (they are complete lines), then every command."""
    items = []
    for e in tasks:
        for command, explanation in e.commands:
            detail = [e.title + (f": {explanation}" if explanation else "")]
            if e.values.get("hint"):
                detail += e.values["hint"].replace("`", "").split("\n")
            items.append(_make_item(command, explanation or e.title, "example", detail, e.search_text))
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
    return [item for _score, _pos, item in scored]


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
