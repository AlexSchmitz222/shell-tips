"""Adapter for the local Linux system (Debian/Ubuntu: uses apt-cache).

This is the only place that touches the filesystem, the environment and other
programs. For another distribution (e.g. dnf instead of apt) only this file
would need a sibling.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from .core import Entry, parse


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


def own_data_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "shell-tips"


def load_entries(name: str, dirs: list[Path], warn: Callable[[str], None]) -> list[Entry]:
    entries: list[Entry] = []
    for d in dirs:
        path = d / name
        if path.is_file():
            try:
                entries += parse(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError) as e:
                warn(f"shell-tips: konnte {path} nicht lesen: {e}")
    return entries


def read_version(program_dir: Path) -> str:
    try:
        return (program_dir / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "?"


def color_wanted(stream) -> bool:
    return stream.isatty() and "NO_COLOR" not in os.environ
