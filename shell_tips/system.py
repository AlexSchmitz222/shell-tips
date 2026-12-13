# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Adapter for the local Linux system (Debian/Ubuntu: uses apt-cache).

This is the only place that touches the filesystem, the environment and other
programs (apt-cache, man, apropos, less), and that loads translations. For another distribution (e.g. dnf instead of apt) only this file
would need a sibling.
"""

from __future__ import annotations

import gettext
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from .core import LANGUAGE_SETTINGS, Entry, _, parse

DOMAIN = "shell-tips"


class LocalSystem:
    """Implements core.System."""

    def expand(self, path: str) -> str:
        return os.path.expanduser(path)

    def exists(self, path: str) -> bool:
        return os.path.exists(path)

    def is_file(self, path: str) -> bool:
        return os.path.isfile(path)

    def is_dir(self, path: str) -> bool:
        return os.path.isdir(path)

    def list_dir(self, path: str) -> list[str]:
        return os.listdir(path)

    def writable(self, path: str) -> bool:
        return os.access(path, os.W_OK)

    def executable(self, path: str) -> bool:
        return os.access(path, os.X_OK)

    def is_root(self) -> bool:
        return os.geteuid() == 0

    def cwd(self) -> str:
        return os.getcwd()

    def env(self, name: str) -> str | None:
        return os.environ.get(name)

    def apt_cache(self, *args: str) -> str | None:
        if not shutil.which("apt-cache"):
            return None
        try:
            return subprocess.run(["apt-cache", *args], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return None


    # --- man pages (man-db) -------------------------------------------------

    def is_command(self, name: str) -> bool:
        return "/" not in name and shutil.which(name) is not None

    def _man(self, *args: str) -> str | None:
        if not shutil.which("man"):
            return None
        env = {k: v for k, v in os.environ.items() if k not in ("MANPAGER", "PAGER", "MAN_KEEP_FORMATTING")}
        env["MANWIDTH"] = "1000"  # one line per paragraph, wrapping is done by us
        try:
            r = subprocess.run(["man", *args], capture_output=True, text=True, timeout=5, env=env)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout if r.returncode == 0 and r.stdout.strip() else None

    def manual(self, name: str, lang: str) -> tuple[str, str] | None:
        if not name or name.startswith("-"):
            return None
        path = self._man("-L", lang, "-w", "--", name)
        if path is None:
            return None
        text = self._man("-L", lang, "--nh", "--nj", "-P", "cat", "--", name)
        if text is None:
            return None
        return text, page_language(path)

    def has_manuals(self, lang: str) -> bool:
        return lang == "en" or os.path.isdir(f"/usr/share/man/{lang}/man1")

    def apropos(self, words: list[str], lang: str) -> str | None:
        if not shutil.which("apropos") or not words:
            return None
        try:
            r = subprocess.run(["apropos", "-L", lang, "-l", "--", *words],
                               capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout


def page_language(path: str) -> str:
    """/usr/share/man/de/man1/ls.1.gz -> 'de'; pages outside a language folder are English."""
    parts = path.split("/")
    if "man" in parts:
        folder = parts[parts.index("man") + 1] if parts.index("man") + 1 < len(parts) else ""
        code = folder.split("_")[0].split(".")[0]
        if not folder.startswith("man") and code.isalpha() and len(code) == 2:
            return code
    return "en"


def path_commands() -> set[str]:
    """Names of all programs in PATH."""
    names: set[str] = set()
    for d in os.environ.get("PATH", "").split(":"):
        try:
            names.update(n for n in os.listdir(d) if os.access(os.path.join(d, n), os.X_OK))
        except OSError:
            pass
    return names


def all_commands_apropos(lang: str) -> str:
    """`apropos` output for every command page (sections 1 and 8), descriptions in lang if possible."""
    if not shutil.which("apropos"):
        return ""
    try:
        return subprocess.run(["apropos", "-L", lang, "-l", "-s", "1:8", "."],
                              capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def terminal_width() -> int:
    return min(shutil.get_terminal_size((100, 24)).columns, 120)


def show(text: str) -> None:
    """Print, and use a pager (less) if the text is longer than the terminal."""
    rows = shutil.get_terminal_size((100, 24)).lines
    if sys.stdout.isatty() and text.count("\n") >= rows - 2 and shutil.which("less"):
        try:
            subprocess.run(["less", "-FRX"], input=text + "\n", text=True)
            return
        except OSError:
            pass
    print(text)


def own_data_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shell-tips"


# --- language ------------------------------------------------------------------

def env_languages() -> list[str | None]:
    """What the system says about the language, most important first (like gettext)."""
    return [os.environ.get(n) for n in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG")]


def read_language_setting() -> str:
    try:
        value = (own_data_dir() / "language").read_text(encoding="utf-8").strip()
    except OSError:
        return "system"
    return value if value in LANGUAGE_SETTINGS else "system"


def write_language_setting(value: str) -> None:
    folder = own_data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "language").write_text(value + "\n", encoding="utf-8")


def load_translation(program_dir: Path, lang: str) -> Callable[[str], str]:
    """gettext for lang from shell_tips/locale (compiled from po/<lang>.po); English needs none."""
    if lang == "en":
        return str
    catalog = gettext.translation(DOMAIN, localedir=program_dir / "shell_tips" / "locale",
                                  languages=[lang], fallback=True)
    return catalog.gettext


def load_entries(name: str, dirs: list[Path], warn: Callable[[str], None]) -> list[Entry]:
    entries: list[Entry] = []
    for d in dirs:
        path = d / name
        if path.is_file():
            try:
                entries += parse(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError) as e:
                warn(_("shell-tips: could not read {path}: {error}").format(path=path, error=e))
    return entries


def read_version(program_dir: Path) -> str:
    try:
        return (program_dir / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "?"


def color_wanted(stream) -> bool:
    return stream.isatty() and "NO_COLOR" not in os.environ
